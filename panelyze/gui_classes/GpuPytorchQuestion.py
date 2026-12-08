"""
The question asked before a job that uses PyTorch, on a Windows PC with a supported AMD or NVIDIA card but without its PyTorch (spec 32): how much faster the job would be on the GPU (measured on the test PC, and estimated for this one), and "Use the CPU" or "Download". Also the yellow line in Status while such a job runs on the CPU.
"""

import flet as ft

from panelyze import gpu_detection
from panelyze.gui_classes import Nord
from panelyze.gui_classes.ProgressPanel import format_duration

# Set by "Use the CPU": the question isn't asked again (see "GUI.ask_about_gpu_pytorch"). The "Before a job, ask..." box in Settings → Storage's GPU PyTorch row, and Reset All Settings, clear it.
USE_CPU_KEY = "gpu_pytorch_use_cpu"
# Below this many times faster (on this PC, or the test PC's when there's no estimate), it isn't worth a download of several GB: not asked.
WORTH_ASKING_SPEEDUP = 1.5


def get_speedups(jobs, gpu_name):
    """
    For each job (keys of "gpu_detection.JOB_BENCHMARKS"): (job, times faster measured on the test PC, estimated for this PC or None).
    """
    cpu = gpu_detection.get_cpu()
    return [(job, *gpu_detection.estimate_speedup(job, gpu_name, cpu)) for job in jobs]


def get_best_speedup(speedups):
    """
    The one shown: this PC's estimate, or the measured one when there's none.
    """
    return max((estimate or measured) for _, measured, estimate in speedups)


def is_worth_asking(speedups):
    return bool(speedups) and get_best_speedup(speedups) >= WORTH_ASKING_SPEEDUP


def format_times(speedup):
    # "10×", "1.7×": a decimal only where it says something.
    return f"{speedup:.0f}×" if speedup >= 3 else f"{speedup:.1f}×"


# How the other jobs are named in "It also speeds up...".
OTHER_JOB_NAMES = {
    "panels": "splitting into panels",
    "translate": "translating",
    "upscale": 'the "Best" upscale',
    "video": "videos that read the text",
}


def get_headline(speedups):
    """
    "The "Best" upscale would be about 10× faster on your PC (our estimate)." with "about 10× faster" in green, to stand out. For a Pipeline, its steps that use PyTorch one by one.
    """

    def green(text):
        return ft.TextSpan(text, ft.TextStyle(color=Nord.GREEN))

    is_estimate = any(estimate for _, _, estimate in speedups)
    where = "on your PC" if is_estimate else "on our test PC"
    estimate_note = ft.TextSpan(
        " (our estimate)" if is_estimate else "",
        ft.TextStyle(color=Nord.TEXT_MUTED, weight=ft.FontWeight.NORMAL),
    )
    if len(speedups) == 1:
        job, measured, estimate = speedups[0]
        name = gpu_detection.JOB_BENCHMARKS[job]["name"]
        spans = [
            ft.TextSpan(f"{name} would be "),
            green(f"about {format_times(estimate or measured)} faster"),
            ft.TextSpan(f" {where}"),
            estimate_note,
            ft.TextSpan("."),
        ]
    else:
        spans = [
            ft.TextSpan(f"These steps would be faster {where}"),
            estimate_note,
            ft.TextSpan(":"),
        ]
        for job, measured, estimate in speedups:
            spans += [
                ft.TextSpan(f"\n• {gpu_detection.JOB_BENCHMARKS[job]['name']}: "),
                green(f"about {format_times(estimate or measured)} faster"),
            ]
    return ft.Text(spans=spans, size=15, weight=ft.FontWeight.BOLD)


def get_other_jobs_text(speedups):
    """
    "It also speeds up the other AI steps: translating, ...": every other job that uses PyTorch, since the GPU PyTorch makes the whole app faster. None when the question already lists them all.
    """
    asked = {job for job, _, _ in speedups}
    others = [name for job, name in OTHER_JOB_NAMES.items() if job not in asked]
    if not others:
        return None
    listed = (
        others[0] if len(others) == 1 else f"{', '.join(others[:-1])} and {others[-1]}"
    )
    return f"It also speeds up the other AI steps: {listed}."


def get_benchmark_table(speedups, with_download):
    """
    What was measured on the test PC, one row per job: the GPU's time, the CPU's, and how many times faster. A Pipeline's Download is the same on both.
    """

    def cell(text, bold=False, color=None):
        return ft.DataCell(
            ft.Text(
                text, size=13, weight=ft.FontWeight.BOLD if bold else None, color=color
            )
        )

    rows = [
        ft.DataRow(
            [
                cell(gpu_detection.JOB_BENCHMARKS[job]["name"]),
                cell(format_duration(gpu_detection.JOB_BENCHMARKS[job]["gpu_seconds"])),
                cell(format_duration(gpu_detection.JOB_BENCHMARKS[job]["cpu_seconds"])),
                cell(format_times(measured), bold=True, color=Nord.GREEN),
            ]
        )
        for job, measured, _ in speedups
    ]
    if with_download:
        rows.append(
            ft.DataRow(
                [cell("Downloading"), cell("the same"), cell("the same"), cell("")]
            )
        )
    return ft.DataTable(
        columns=[
            ft.DataColumn(ft.Text(heading, size=13, color=Nord.TEXT_MUTED))
            for heading in ["", "GPU", "CPU", "GPU is"]
        ],
        rows=rows,
        column_spacing=20,
        heading_row_height=32,
        data_row_min_height=32,
        data_row_max_height=40,
    )


def get_details(gpu_name):
    """
    What "How we worked this out" shows: how this PC compares with the test PC, and why a GPU is faster.
    """
    test_pc = gpu_detection.TEST_PC
    cpu = gpu_detection.get_cpu()
    gpu_tflops = gpu_detection.get_gpu_tflops(gpu_name)
    if gpu_tflops and cpu:
        estimate = (
            f"Your GPU ({gpu_name}) can do about {gpu_tflops:.0f} trillion calculations a second at most, "
            f"and your CPU about {gpu_detection.get_cpu_tflops(cpu):.1f} trillion "
            f"({cpu['cores']} cores at {cpu['ghz']:.1f} GHz). Ours: about {test_pc['gpu_tflops']:.0f} and "
            f"{test_pc['cpu_tflops']:.1f} trillion. Your PC's numbers are an estimate: our measured times, "
            "scaled by how your GPU and CPU compare with ours."
        )
    else:
        estimate = f"There's no estimate for your GPU ({gpu_name}): it isn't in our list, so these are our test PC's numbers."
    return "\n\n".join(
        [
            estimate,
            "Why a GPU is faster: AI models are mostly a huge number of simple calculations. "
            "A CPU has a few cores that each do one thing after another; a GPU has thousands "
            "of small ones that do the same calculation on many numbers at once.",
        ]
    )


def make_question_dialog(
    speedups,
    gpu_name,
    download_size_text,
    on_use_cpu,
    on_download,
    on_close,
    with_download,
):
    test_pc = gpu_detection.TEST_PC
    content = [
        get_headline(speedups),
        ft.Text(
            get_other_jobs_text(speedups),
            visible=bool(get_other_jobs_text(speedups)),
        ),
        ft.Text(
            f"Measured on one of our test chapters, on our test PC, with a GPU ({test_pc['gpu_name']}) and a CPU ({test_pc['cpu_name']}):",
            size=13,
            color=Nord.TEXT_MUTED,
        ),
        get_benchmark_table(speedups, with_download),
        ft.Text(
            f"It needs the GPU PyTorch: a {download_size_text} download (its progress and Cancel are in Status), "
            "then Panelyze restarts by itself to use it (a few seconds). You can also download it later in Settings → Storage."
        ),
        ft.ExpansionTile(
            title=ft.Text("How we worked this out", size=14),
            text_color=Nord.TEXT_BRIGHT,
            tile_padding=0,
            controls_padding=ft.padding.only(bottom=10),
            controls=[ft.Text(get_details(gpu_name), size=13, color=Nord.TEXT_MUTED)],
        ),
    ]
    return ft.AlertDialog(
        modal=True,
        # The X closes it without choosing: the job doesn't start, and it's asked again next time.
        title=ft.Row(
            [
                ft.Text("Use your GPU?", size=18, weight=ft.FontWeight.BOLD),
                ft.IconButton(
                    ft.Icons.CLOSE,
                    icon_color=Nord.TEXT,
                    style=Nord.icon_button_style(),
                    tooltip=Nord.tooltip("Close (decide later)"),
                    on_click=on_close,
                ),
            ],
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
        ),
        content=ft.Column(content, tight=True, scroll=ft.ScrollMode.AUTO, width=520),
        actions=[
            ft.TextButton(
                "Use the CPU",
                on_click=on_use_cpu,
                style=ft.ButtonStyle(
                    color=Nord.TEXT_BRIGHT,
                    shape=Nord.SQUARE,
                    side=Nord.get_focus_border(),
                ),
            ),
            ft.ElevatedButton(
                style=Nord.button_style("primary"),
                text="Download",
                on_click=on_download,
            ),
        ],
    )


def get_cpu_tip(speedups, gpu_name):
    """
    The yellow line in Status while the job runs on the CPU (see "ProgressPanel.gpu_tip").
    """
    return f"Your GPU ({gpu_name}) would make this about {format_times(get_best_speedup(speedups))} faster."
