# Magi v2 model code

These 4 `.py` files are copied from the [Magi v2 model on Hugging Face](https://huggingface.co/ragavsachdeva/magiv2) by Ragav Sachdeva, at revision `fbc890fec52977142e8ee00bfe26e9458b65517c`, unchanged except for one function: `sort_texts_within_panel` in `utils.py` never reads a text before a text right above it (spec 35 part C). Keeping them here (instead of letting `transformers` download them with `trust_remote_code`) means the app never downloads code at run time and can be packaged into a standalone app.

- `panels_config.json`: Magi without its text reading (OCR) and character parts. Used by Pages to Panels with the small `panels_fp16.safetensors` weights file (88 MB, with the tiny parts that link text to its speaker and tail). That file isn't in git; `panelyze/magi.py` builds it from the full model the first time it's needed, and again when it's from an older version (see `build_panels_model_file`), and the Mac app build bundles it.
- `full_config.json`: the full Magi, used by Images to Video to read the text. Its weights (about 2 GB) are downloaded from Hugging Face the first time they're needed.

Magi's license: free for personal, research, non-commercial and not-for-profit use. See the model page for details.
