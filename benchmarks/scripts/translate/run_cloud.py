# Translate pages [start, start+n) of a chapter with a cloud translator (gemini, chatgpt or claude), timing each page and adding up the tokens each answer reports, then the cost. The API key comes from the ".env" file (never printed). Args: repo chapter_dir out_dir engine model target start n
import json
import os
import sys
import time

sys.path.insert(0, sys.argv[1])
import anthropic.resources.beta.messages as anthropic_messages
import openai
import openai.resources.chat.completions as openai_completions

from panelyze import translate
from panelyze.utils import list_images

chapter, out, engine, model, target, start, n = (
    sys.argv[2],
    sys.argv[3],
    sys.argv[4],
    sys.argv[5],
    sys.argv[6],
    int(sys.argv[7]),
    int(sys.argv[8]),
)
# Dollars per million tokens (input, output), from the providers' pages (checked 2026-11-30). Thinking is billed as output.
PRICES = {
    "gemini-3.8-flash": (0.75, 3.75),
    "gpt-6-sol": (2, 10),
    "claude-opus-5-5": (4, 20),
    "claude-sonnet-5-5": (2, 10),
}
usages = []


def keep_usage(create):
    def wrapped(*args, **kwargs):
        # REASONING_EFFORT=low (etc.) sets the thinking effort instead of the app's (Gemini: "low"); "default" leaves it out, the model's own default.
        effort = os.environ.get("REASONING_EFFORT")
        if effort and engine != "claude":
            kwargs["reasoning_effort"] = openai.omit if effort == "default" else effort
        response = create(*args, **kwargs)
        usage = response.usage
        if engine == "claude":
            input_tokens = (
                usage.input_tokens
                + (usage.cache_read_input_tokens or 0)
                + (usage.cache_creation_input_tokens or 0)
            )
            output_tokens = usage.output_tokens
        else:
            input_tokens = usage.prompt_tokens
            # The total includes thinking, which some services leave out of completion_tokens.
            output_tokens = usage.total_tokens - usage.prompt_tokens
        usages.append((input_tokens, output_tokens))
        return response

    return wrapped


openai_completions.Completions.create = keep_usage(
    openai_completions.Completions.create
)
anthropic_messages.Messages.create = keep_usage(anthropic_messages.Messages.create)

names = [os.path.basename(p) for p in list_images(chapter)][start : start + n]
settings = {
    "engine": engine,
    "model": model,
    "target_language": target,
    "keep_honorifics": True,
    "font": "Bubble Sans",
    "send_page_image": True,
    "api_key": translate.get_api_key(engine, ""),
}
translate.check_engine_ready(settings)
times = []
original = translate.translate_page


def timed(*args, **kwargs):
    started = time.time()
    result = original(*args, **kwargs)
    times.append(round(time.time() - started, 1))
    return result


translate.translate_page = timed
translate.translate_chapter(chapter, names, out, settings)
input_tokens = sum(usage[0] for usage in usages)
output_tokens = sum(usage[1] for usage in usages)
price_in, price_out = PRICES[model]
cost = (input_tokens * price_in + output_tokens * price_out) / 1_000_000
print("LLM per page", times)
print(
    f"requests {len(usages)}, input tokens {input_tokens}, output tokens {output_tokens}, cost ${cost:.4f}"
)
with open(os.path.join(out, "usage.json"), "w") as file:
    json.dump(
        {
            "model": model,
            "seconds_per_page": times,
            "requests": usages,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "cost": round(cost, 4),
        },
        file,
        indent=1,
    )
