import flet as ft

import panelyze.gui_classes.Nord as Nord


# What the harder settings do, shown by the "?" next to them: a picture of a real page with the setting off and on, or with each choice (in "assets/help/"), and a few plain lines. A line that starts with a short label ("Off:", "On:", a choice's name) shows the label as a pill (see "get_help_line"), and the "In the picture:" line goes right under the picture (see "get_help_lines").
SETTING_HELP = {
    "show_full_characters": {
        "title": "Show full characters",
        "image": "show-full-characters.webp",
        "source": "Kamisama Hajimemashita Ch. 2, page 19",
        "text": [
            "Shows a character who crosses a panel's edge whole in one image, instead of only in pieces.",
            "Off: each panel is cut as it's drawn, the way most people read a page: a character crossing a panel's edge is seen in pieces, one panel at a time.",
            'On: a panel that shows most of the character, or that an extra image of them would mostly repeat, grows to show all of them. If none does, they get an extra image of their own. Either way the line from another panel is still read in its own panel, and "Hide repeated text" blanks its copy.',
            "In the picture: when it's off, the girl with the briefcase is cut in two, her head in image 3 and the rest of her in image 5. When it's on, image 3 grows to show all of her (orange).",
            "Note: Magi sometimes sees only part of a person (just the legs, or not the very bottom of a shoe), so a little can still be cut.",
            "Tip: turn it off to see each panel only as it's drawn.",
        ],
    },
    "hide_repeated_text": {
        "title": "Hide repeated text",
        "image": "hide-repeated-text.webp",
        "source": "Shachou to Sake to Hoshi Vol. 3 Ch. 17, page 21",
        "text": [
            "A panel is cut from the page as a rectangle, so it can show part of a speech bubble from the panel next to it, or a whole one that another panel shows too.",
            'On: each line stays in one image: the first one you read that shows it whole (an image made by "Show full characters" only if no other one does, its speaker\'s panel with "Keep speech bubbles with their speaker", and the panel it was read in when another grows for "Show full characters"). Where else it shows up, its letters are erased and the bubble is left empty, so you don\'t read it twice.',
            "Off: every image shows everything inside its rectangle.",
            'In the picture: images 2 and 4 are where "This isn\'t perfect understanding or…", "Sparks flying." and "Instead it\'s…" are read. Images 3 and 5 show them again, cut off at their edges (in orange). With this setting on, those copies are empty.',
            "Note: only text in a speech bubble or on one flat color is erased. Text drawn on the art stays.",
        ],
    },
    "bubbles_with_speaker": {
        "title": "Keep speech bubbles with their speaker",
        "image": "bubbles-with-speaker.webp",
        "source": "One Piece Vol. 24 Ch. 225, page 8",
        "text": [
            "A speech bubble drawn across the edge of two panels can be read in the panel next to the one who says it.",
            'On: if Magi sees who says the line, and that character\'s panel cuts the bubble, the panel grows a little to hold it, so the line is read next to its speaker. With "Hide repeated text", its copy in the other panel is erased.',
            "Off: each line is read in the first panel that shows it whole, as it's drawn. With \"Hide repeated text\" off too, it's in both panels.",
            "In the picture: Nami's \"…What did you just say!?\" is read in image 5, over Luffy's hand. When it's on, image 6, where Nami is, grows to hold it, and it's read there.",
            "Note: Magi's guess of who's talking is right most of the time, but not always: a bubble on a panel's edge can go to the character nearest to it.",
        ],
    },
    "skip_side_text": {
        "title": "Skip text outside panels",
        "image": "skip-side-text.webp",
        "source": "Tonikaku Kawaii Ch. 2, page 2",
        "text": [
            "For series with notes, blurbs or ads in the side margins of the page (like Tonikaku Kawaii or Yotsuba to!).",
            "On: text, and any drawing, in the left and right margins, outside the panels, isn't shown. Speech bubbles between panels, and titles right above a panel, still are.",
            "Off: best for most series. Any text outside the panels is shown too, so no line is lost.",
            "In the picture: the Japanese note down the right margin (in yellow) was image 1. With the setting on, the note is left out.",
        ],
    },
    "split_tall_panels": {
        "title": "Split very tall panels for phones",
        "image": "split-tall-panels.webp",
        "source": "SSS-Class Revival Hunter (SSS-geup Jugeoya Saneun Hunter) Ch. 153",
        "text": [
            "For webtoons. Cuts a panel taller than 2 phone screens into pieces that each fit on one screen.",
            "Off: a very tall panel stays one image, too small to read on a phone without zooming in.",
            "On: it's cut into pieces that each fill the screen. The cuts go through the quietest rows (white space, a panel border), never through a line of text.",
            "Note: most panels are much shorter, so this rarely changes anything. It happens in webtoons, where the art can run down the strip with no gap (like the fire in the picture), so the whole stretch is found as one panel.",
            "In the picture: a panel 4.8 screens tall, as one image (off) and as 5 images that each fill the screen (on).",
        ],
    },
    "split_panels_again": {
        "title": "Split into panels again",
        "text": [
            "Whether a chapter that was already split into panels is split again.",
            "Off: a chapter already split with the same settings is skipped, and its panels are kept. This saves time when you run a folder again.",
            "On: every chapter is split again from the start, and its panels are replaced.",
            "Tip: turn it on after updating Panelyze, to get the panels its newest version makes.",
            "Note: changing a setting that changes the result redoes a chapter. Comic files are still made for the chapters that are skipped, so turning comic files on and running again adds them without redoing anything.",
        ],
    },
    "replace_existing_manga": {
        "title": "Download again",
        "text": [
            "Whether something that's already in the folder is downloaded again. For every site: MangaDex, Comix, the Internet Archive and web pages.",
            "Off: a chapter that's already in the folder, with all its pages, is skipped. On MangaDex, a page that's missing or was changed is downloaded again on its own. On the other sites, a chapter with a page missing is downloaded again whole.",
            "On: everything the link asks for is downloaded again and replaces what's there. Use it when the source changed: a new upload of a chapter on MangaDex or Comix, or a web page whose images changed.",
            "Tip: it stays on until you untick it, so every download is done again until then.",
        ],
    },
    "upscale_again": {
        "title": "Upscale again",
        "text": [
            "Whether a chapter that was already upscaled is upscaled again.",
            "Off: a chapter already upscaled from the same images with the same settings is skipped, and its images are kept. A job that stopped carries on where it was. A chapter where some images failed only has those done again.",
            "On: every chapter is upscaled again from the start, and its images are replaced.",
            "Note: changing a setting that changes the result (e.g. Sharpness) redoes a chapter. Comic files are still made for the chapters that are skipped, so turning comic files on and running again adds them without redoing anything.",
        ],
    },
    "translate_again": {
        "title": "Translate again",
        "text": [
            "Whether a chapter that was already translated is translated again.",
            "Off: a chapter already translated from the same pages with the same settings is skipped, and its pages are kept. A job that stopped carries on where it was.",
            "On: every chapter is translated again from the start: the translator reads every page again, and the pages are replaced. Lines fixed by hand are lost, and a cloud translator (Gemini, ChatGPT, Claude) is paid again for every page.",
            "Tip: it stays on until you untick it, so untick it once the chapters are done.",
            "Note: with it off, a chapter whose lines were fixed by hand (in its translation.json) is lettered again on its own, with the fix. A change of font or look letters it again too, without asking the translator again.",
            "Note: changing a setting that changes the result redoes a chapter. Comic files are still made for the chapters that are skipped, so turning comic files on and running again adds them without redoing anything.",
        ],
    },
    "video_again": {
        "title": "Make the video again",
        "text": [
            "Whether a chapter whose video was already made gets a new one.",
            "Off: a chapter whose video was made from the same panels with the same settings is skipped, and its video is kept. A job that stopped carries on where it was.",
            "On: every chapter's video is made again, and replaces the old one.",
            "Note: a chapter whose transcript.txt was edited by hand gets a new video on its own, with the edit.",
        ],
    },
    "highlight_text_boxes_in_images": {
        "title": "Highlight text boxes in images",
        "image": "highlight-text-boxes.webp",
        "source": "Eleceed Ch. 2, page 1",
        "text": [
            "A box around the lines in each panel of the video. The box's colors, width and padding are set below.",
            "On: with text-to-speech or reading speed, each panel is shown once for each of its lines, with a box around the line being read, so you can follow along.",
            "On: with a fixed time per image, each panel is shown once, with a box around every line.",
            "Off: each panel is shown once, with no boxes.",
            "In the picture: a panel with 3 lines. Off, it's shown once. On, it's shown 3 times, once for each line.",
        ],
    },
    "text_box_look": {
        "title": "Border color, style, background and padding",
        "image": "text-box-look.webp",
        "source": "Eleceed Ch. 2, page 1",
        "text": [
            "How the box around each line looks in the video.",
            "Border: its color, width and style (solid, dotted, dashed, dash-dot).",
            "Background: the color over the text, and how see-through it is (0 is clear, 1 is solid).",
            "Padding: the room between the text and the box.",
            "In the picture: a plain box, then one change at a time.",
        ],
    },
    "reading_direction": {
        "title": "Reading direction",
        "image": "reading-direction.webp",
        "source": "Shachou to Sake to Hoshi Ch. 4, page 11",
        "text": [
            "The order each page's panels are put in, and the order their text is read in.",
            "Automatic: the direction saved by the download (MangaDex and Comix give one), or else manga order. Pages laid out as 4-koma strips are found by themselves.",
            "Right to left (Manga): the top right panel first, then to the left, row by row.",
            "Left to right (Comics): the top left panel first, then to the right, like American comics.",
            "Webtoon (Vertical scroll): one long strip, read from top to bottom.",
            "4-koma (Strips): strips of 4 panels, read top to bottom, the right strip first.",
            "In the picture: the same page read both ways. Each row is read from the right in manga, and from the left in comics.",
        ],
    },
    "upscale_model": {
        "title": "Upscale model",
        "image": "upscale-model.webp",
        "source": "Shachou to Sake to Hoshi Ch. 3, page 13",
        "text": [
            "The AI model that makes the images bigger and sharper.",
            "Standard: good quality, a little softer. Uses waifu2x.",
            "Best: the cleanest lines and dot shading. Uses MangaJaNai for black and white images and IllustrationJaNai for color. Downloads its models the first time (252 MB).",
            "In the picture: the president's eye at 1440p, zoomed in. \"Not upscaled\" is the downloaded image just stretched to that size, so it's blurry. Standard and Best are what each AI model makes of it.",
        ],
    },
    "sharpness": {
        "title": "Sharpness",
        "image": "sharpness.webp",
        "source": "Shachou to Sake to Hoshi Ch. 3, page 13",
        "text": [
            "How big, and so how sharp, each upscaled image is. It sets the longest side, like a video's quality. With Best, an image already that big is kept as it is.",
            "Higher is sharper when you zoom in or watch on a big screen, but slower, with bigger files.",
            "540p: a little soft even on phones. The fastest, on series with small panels.",
            "720p: fine on phones and handhelds like the Steam Deck, a little soft when zoomed in. Up to twice as fast as 1080p.",
            "900p: looks like 1080p on phones, and faster on series with small panels.",
            "1080p: sharp on phones, tablets, and 1080p laptops and monitors.",
            "1440p: a little crisper full screen on a Mac (Retina) or a 1440p monitor, or zoomed in on a big iPad.",
            "4K: sharp on any screen, even a 4K monitor.",
            "8K: for zooming in a lot or printing.",
            "In the picture: the same eye before upscaling, then at each sharpness, zoomed in to the same size. 540p is the softest, 8K the sharpest.",
        ],
    },
    "noise_level": {
        "title": "Smoothing",
        "image": "smoothing.webp",
        "source": "Yotsuba to! Ch. 2, page 7",
        "text": [
            "How much of a download's grain and blockiness is smoothed away while it's upscaled. Only for Standard: Best smooths by itself.",
            "Off: nothing is smoothed, so any blockiness gets bigger too.",
            "Light: a little, and every detail is kept. Right for most chapters.",
            "Medium: for rough or blocky downloads, like small or old color ones.",
            "Strong: for very rough downloads. Can blur the dot shading of black and white manga.",
            "Strongest: the smoothest, but it wipes out dot shading and thin lines, so faces can look flat.",
            "In the picture: a small JPG download, zoomed in. As it goes up, the gray blotches the JPG left around the lines go, and the shading gets flatter.",
        ],
    },
    "video_aspect_ratio": {
        "title": "Video shape",
        "image": "video-shape.webp",
        "source": "Dragon Ball (Official Colored) Ch. 93, page 3, and Ch. 4, page 11",
        "text": [
            "The shape of the video. Each panel is made as big as fits, with black bars around the rest.",
            "16:9 Landscape: for YouTube. Wide panels fill it.",
            "9:16 Vertical: for TikTok, YouTube Shorts and Instagram Reels. Tall panels and webtoons fill it.",
            "1:1 Square: in between.",
            "In the picture: the same wide and tall Dragon Ball panels in each shape, at their real sizes for 1080p.",
        ],
    },
    "group_panels_by_page": {
        "title": "Group panels by page",
        "image": "group-panels-by-page.webp",
        "source": "Shachou to Sake to Hoshi Ch. 2, pages 1 to 4",
        "text": [
            "Whether to save the panels in one folder for each page, instead of one folder for the whole chapter.",
            "Off: all of a chapter's panels go in one folder, numbered in reading order (panel_1, panel_2, ...). Images to Video uses this folder.",
            "On: the panels go in a separate \"<series> (grouped by page)\" folder, where each page gets its own folder (page_1, page_2, ...) with that page's panels, numbered from 1. Handy to look through the panels page by page. Images to Video doesn't use these folders, and their text isn't saved.",
            "In the picture: the real folders Pages to Panels made from these 4 pages.",
        ],
    },
    "save_as_cbz": {
        "title": "Also save each chapter as a .cbz file",
        "image": "save-as-cbz.webp",
        "source": "Shachou to Sake to Hoshi Ch. 3",
        "text": [
            "A .cbz file is a whole chapter in one file, to read in a comic reader app like Panels (iPhone and iPad) or Mihon (Android).",
            "It's saved next to the chapter's folder, for downloaded chapters (the Download tab), translated pages (Translate), panels (Pages to Panels) and upscaled images (Upscale).",
            "No: only the folder of images.",
            "Full quality: the images as they are. Choose it for upscaled chapters you want to zoom into (4K, 8K), since Small shrinks them to a tablet's screen.",
            "Small: WebP 85, no bigger than a tablet's screen. Black and white pages are saved in grayscale, which is smaller and looks the same; color pages stay in color. A page that would come out bigger is kept as it is. It saves the most on big PNG pages: Shachou Ch. 3 went from 27.4 MB to 8.8 MB and looks the same.",
            "Note: pages already saved small save little. Upscaled Dragon Ball Ch. 1 (WebP) went from 44.8 to 37.7 MB, and a small JPG download (Yotsuba to! Ch. 2) only from 3.3 to 3.2 MB (the pages that WebP would make bigger are kept as they are).",
            "In the picture: Shachou Ch. 3 as a .cbz, and the same part of its first page from each file, zoomed in.",
        ],
    },
    "keep_only_comic_files": {
        "title": "Keep only the .cbz files",
        "image": "keep-only-comic-files.webp",
        "source": "Eyeshield 21 Ch. 1, upscaled at 1440p",
        "text": [
            "Saves disk space. A .cbz already holds a copy of the chapter's images, so keeping the images as well takes about twice the space.",
            "Off: the images stay in their folders, next to the .cbz.",
            "On: a chapter's images are deleted as soon as its .cbz is made, so only the .cbz is left. In a Pipeline, the last step's images go the same way, and the earlier steps' images (downloaded pages, panels) are deleted when the whole run finishes: the next step still needs them, and a stopped run can carry on from them.",
            "Note: only the tab's own output is deleted, never the images you picked as input. A chapter that failed keeps its images, so running it again redoes just that chapter.",
            'Note: a chapter with an up-to-date .cbz counts as done and is skipped next time. To redo it with new settings (e.g. another Sharpness), tick "... again" in that tab.',
            "Note: a MangaDex or Comix chapter kept only as its .cbz isn't downloaded again either, in the Download tab or a Pipeline (whose last step's .cbz counts). Tick \"Download again even if already downloaded\" to get its images back.",
            "Note: a Pipeline that makes a video uses the images in those .cbz files, so nothing before the video is done again. With other steps picked (e.g. Pages to Panels off), the .cbz isn't used and the chapter is done again.",
            "In the picture: one chapter of Eyeshield 21. In the Upscale Images tab, 304 MB with it off and 155 MB with it on. Through the Pipeline (Download, Pages to Panels, Upscale), 358 MB off and 155 MB on.",
        ],
    },
    "use_start_and_end_chapters": {
        "title": "Only some chapters",
        "image": "only-some-chapters.webp",
        "source": "Shachou to Sake to Hoshi Ch. 49 to 70 (MangaDex)",
        "text": [
            "Downloads only the chapters from one number to another (MangaDex and Comix), e.g. 50 to 51.",
            "Off: every chapter the link has.",
            "On: only the chapters from the first number to the second, both included. A chapter numbered in between, like a special chapter 50.5, comes too.",
            "In the picture: chapters 50 to 51 keep Ch. 50, 50.5 and 51; Ch. 49 and Ch. 70 are left out.",
        ],
    },
    "use_start_and_end_volumes": {
        "title": "Only some volumes",
        "image": "only-some-volumes.webp",
        "source": "Shachou to Sake to Hoshi Ch. 42 to 70 (MangaDex)",
        "text": [
            "Downloads only the chapters of these volumes (MangaDex only), e.g. volumes 1 to 3.",
            "Off: every volume, and the chapters that aren't in a volume yet.",
            "On: only those volumes' chapters. The chapters that aren't in a volume yet (often a running series' newest ones) are left out.",
            "In the picture: volumes 7 to 7 keep Ch. 43 to 49; Vol. 6, Vol. 8 and Ch. 70 (no volume yet) are left out.",
        ],
    },
    "use_start_and_end_pages": {
        "title": "Only some pages",
        "image": "only-some-pages.webp",
        "source": "Shachou to Sake to Hoshi Vol. 7 Ch. 43 (MangaDex)",
        "text": [
            "Downloads only some pages of each chapter (MangaDex only), counted from 1, e.g. pages 1 to 3 to try a series quickly.",
            "Off: every page.",
            "On: only the pages from the first number to the second, in every chapter the link has.",
            "In the picture: pages 1 to 3 keep the first three pages; pages 4 to 6 are left out.",
        ],
    },
    "use_chapter_title": {
        "title": "Include Chapter Title in Folder Names",
        "image": "chapter-title-in-folder-names.webp",
        "source": "Shachou to Sake to Hoshi Vol. 8 (MangaDex)",
        "text": [
            "Whether each chapter's folder (and its comic file) is named with the chapter's title (MangaDex only).",
            'Off: "Vol. 8 Ch. 50". Short, but you can\'t tell the chapters apart by name.',
            'On: "Vol. 8 Ch. 50 - Boss and The Press Conference". Easier to find a chapter in the folder and in a reader app.',
            "In the picture: the same three chapters' folders, without and with their titles.",
        ],
    },
    "no_oneshot_chapters": {
        "title": "No Oneshot Chapters",
        "image": "no-oneshot-chapters.webp",
        "source": "Eyeshield 21 (MangaDex)",
        "text": [
            "Leaves out a series' oneshot (MangaDex only), a separate story that's often the pilot that came before the series.",
            'Off: the oneshot is downloaded with the chapters, in a folder called "Oneshot".',
            "On: only the series' chapters.",
            "In the picture: Eyeshield 21's oneshot, the pilot, is left out; Vol. 1 Ch. 1 and Ch. 2 are kept.",
        ],
    },
    "upload_choice": {
        "title": "Which upload",
        "image": "which-upload.webp",
        "source": "Kaguya-sama: Love is War Vol. 20 Ch. 200 (MangaDex), the same page from three groups, and Zaibatsu's group page",
        "text": [
            "Which translation is downloaded when several groups uploaded the same chapter (MangaDex only). They can differ in the words and in how clean the scan is.",
            "The newest: the latest upload, often a newer, cleaner scan.",
            "The first: the oldest upload, often the original group's.",
            "This group's: the uploads of the group whose link you paste (from its page on MangaDex). A chapter that group didn't translate still comes, from another group (its newest upload).",
            "In the picture: Kaguya-sama Ch. 200 from TOOR Scans (2022, the newest), alt.ver. (2020, the first) and Zaibatsu (its group page below).",
        ],
    },
    "use_volume_cover": {
        "title": "Add volume covers",
        "image": "volume-covers.webp",
        "source": "Shachou to Sake to Hoshi Vol. 7 Ch. 43",
        "text": [
            "Adds the cover of each volume (MangaDex downloads only) as the first page of the volume's first chapter, like opening a printed volume.",
            "On: the volume's first chapter starts with its cover. It's in the comic file too, and in a video. If MangaDex only has the cover in another language (often Japanese), that one is used: it's the art that matters.",
            "Off: only the chapters' own pages.",
            "Note: some groups already start a volume's first chapter with its cover, so it can show twice there.",
            "In the picture: Vol. 7's first chapter gets its cover before its pages; the next chapter stays as it was.",
        ],
    },
    "group_by_volume": {
        "title": "Group chapters by volume",
        "image": "group-chapters-by-volume.webp",
        "source": "Shachou to Sake to Hoshi Vol. 1 Ch. 1 and 1.5, Vol. 2 Ch. 8 and 9, Vol. 9 Ch. 56 and 57, and Ch. 70",
        "text": [
            "Puts each volume's chapters in a folder of their own (MangaDex downloads only: Comix doesn't say which volume a chapter is in).",
            "Off: every chapter goes right in the series' folder.",
            "On: Shachou/Vol. 1/Vol. 1 Ch. 1, Shachou/Vol. 2/Vol. 2 Ch. 8, and so on. The chapters that aren't in a volume (the newest ones, extras, oneshots) go in Shachou/Without Volume. A series with no volumes on MangaDex isn't grouped.",
            "Every tab and the Pipeline keep the volume folders, and so do the .cbz files (one for each chapter, in Comic Files/Shachou/Vol. 1/...).",
            "Note: it downloads each volume on its own, so a long series takes a little longer to start. A series you already downloaded without it is downloaded again into the volume folders, and so is a newest chapter once MangaDex puts it in a volume (the copy in Without Volume stays).",
            'In the picture: the same chapters with it off and on. Only the first two of each volume are shown, and "…" stands for the rest.',
        ],
    },
    "use_web_page_min_size": {
        "title": "Only keep bigger images",
        "image": "web-page-min-size.webp",
        "source": "Yotsuba to! Ch. 2, pages 4 to 6",
        "text": [
            "For downloads from a web page, where every image on the page is saved.",
            "Off: every image is saved, so logos, avatars, icons and ads too.",
            "On: only images whose shorter side is at least the size set below. Comic pages are bigger than that; logos, avatars and ads aren't.",
            "In the picture: a web page's images, with the small ones left out.",
        ],
    },
    "translate_send_page_image": {
        "title": "Send the page image",
        "image": "send-page-image.webp",
        "source": "Shachou to Sake to Hoshi Ch. 3 in Japanese, page 6",
        "text": [
            "For AI translation models that can see images. The page goes along with its text, so the model sees who's speaking and which line goes in which bubble, and can fix reading mistakes.",
            "On: better translations, but slower. On a PC with an AMD Radeon RX 6700 XT, TranslateGemma 12B took about 35 seconds a page instead of 10 (Shachou to Sake to Hoshi Ch. 3).",
            "Off: faster, but the model can't see who's who: a woman can become \"he\", or a line can end up in the wrong bubble.",
            "Note: it's hidden for models that can't see images.",
            'In the picture: a bubble translated from Japanese by TranslateGemma 12B. The president is a young woman. Without the page, the model can\'t see her and calls her "he". With it, she\'s "she".',
        ],
    },
    "translate_keep_honorifics": {
        "title": "Keep Japanese honorifics",
        "image": "keep-honorifics.webp",
        "source": "Fruits Basket Ch. 2, page 3",
        "text": [
            "For Japanese pages only. When they're translated into English, this decides if the honorifics stay in the English text. Honorifics are the endings Japanese adds to names to show respect or closeness: -san, -chan, -kun, -sama, senpai.",
            'On: they\'re kept, as most fan translations do ("Honda-san", "Tohru-chan").',
            'Off: they\'re turned into plain English or left out ("Miss Honda", "Tohru").',
            "In the picture: two bubbles from Fruits Basket's English release, which kept the honorifics (on), and the same bubbles lettered again without them (off), to show the difference.",
        ],
    },
}

# The widest a help dialog with a picture gets (a Bootstrap container's width).
HELP_DIALOG_WIDTH = 1140


def split_label(line):
    """
    ("Off", "every image is saved...") for a line that starts with a short label, or (None, line).
    """
    label, separator, rest = line.partition(": ")
    if separator and len(label) <= 45 and "." not in label:
        return label, rest
    return None, line


def is_note(label):
    return label.split()[0].rstrip(",").lower() in ("note", "tip")


def is_off(label):
    return label.split()[0].rstrip(",").lower() in ("off", "no")


def is_on(label, is_checkbox=True):
    return is_checkbox and label.split()[0].rstrip(",").lower() == "on"


def get_checkbox(label, is_checkbox=True):
    """
    In a checkbox's help (it has an "On"), the checkbox drawn before "OFF" (empty) and "ON" (ticked, filled blue), like in the pictures. None for any other line.
    """
    if is_on(label, is_checkbox):
        return ft.Icon(ft.Icons.CHECK_BOX, size=20, color=Nord.ACCENT)
    if is_checkbox and is_off(label):
        return ft.Icon(ft.Icons.CHECK_BOX_OUTLINE_BLANK, size=20, color=Nord.TEXT)
    return None


def get_label_pill(label, is_checkbox=True):
    """
    A line's label as a small pill, like the ones in the pictures. In a checkbox's help (it has an "On"), "OFF" is red and "ON" green, in capitals. A note or tip is purple, and a choice's name looks like a dropdown (blue edge), "No" included when there's no "On" ("No", "Full quality", "Small").
    """
    background, text_color, border = Nord.SURFACE_HIGH, Nord.TEXT_BRIGHT, None
    if is_checkbox and is_off(label):
        background, text_color = Nord.RED_BUTTON, "white"
    elif is_on(label, is_checkbox):
        background, text_color = Nord.GREEN, Nord.BACKGROUND
    elif is_note(label):
        # Darker than the page's color, so it passes WCAG AA (4.5:1) on the purple.
        background, text_color = Nord.PURPLE, "#242933"
    else:
        border = ft.border.all(1, Nord.BLUE)
    # Semi-bold, and a checkbox's "OFF" / "ON" in capitals, like the pills drawn in the pictures.
    return ft.Container(
        content=ft.Text(
            label.upper() if get_checkbox(label, is_checkbox) else label,
            size=13,
            weight=ft.FontWeight.W_600,
            color=text_color,
        ),
        bgcolor=background,
        border=border,
        border_radius=10,
        padding=ft.padding.symmetric(horizontal=9, vertical=2),
    )


def get_help_line(line, is_first=False, is_checkbox=True):
    """
    One line of a setting's help. One that starts with a short label ("Off: ...", "Light: ...") shows the label as a pill next to the rest (see "get_label_pill"). A first line without one (what the setting is for) is a little bigger and brighter.
    """
    label, rest = split_label(line)
    if label:
        checkbox = get_checkbox(label, is_checkbox)
        return ft.Row(
            ([checkbox] if checkbox else [])
            + [
                get_label_pill(label, is_checkbox),
                # "they're kept" reads as its own sentence next to the pill: "They're kept".
                ft.Text(rest[:1].upper() + rest[1:], color=Nord.TEXT, expand=True),
            ],
            spacing=10,
            vertical_alignment=ft.CrossAxisAlignment.START,
        )
    if is_first:
        return ft.Text(
            line, size=15, weight=ft.FontWeight.W_500, color=Nord.TEXT_BRIGHT
        )
    return ft.Text(line, color=Nord.TEXT)


def get_help_lines(help_info):
    """
    The help's lines in parts: the caption under the picture ("In the picture: ..."), what the setting does (the lines without a label), the choices ("Off", "On", ...), then notes and tips, with a thin line between each part.
    """
    caption = next(
        (line for line in help_info["text"] if line.startswith("In the picture: ")),
        None,
    )
    lines = [line for line in help_info["text"] if line != caption]
    about = [line for line in lines if not split_label(line)[0]]
    choices = [line for line in lines if split_label(line)[0]]
    # In the pictures' order: "Off" first (it's on the left).
    choices.sort(key=lambda line: not is_off(split_label(line)[0] or ""))
    controls: list[ft.Control] = [
        get_help_line(line, is_first=number == 0) for number, line in enumerate(about)
    ]
    notes = [line for line in choices if is_note(split_label(line)[0] or "")]
    options = [line for line in choices if line not in notes]
    has_on = any(is_on(split_label(line)[0] or "") for line in options)
    # A thin line between the parts, so the notes don't look like one more choice.
    for part in (options, notes):
        if controls and part:
            controls.append(
                ft.Divider(height=8, color=ft.Colors.with_opacity(0.3, Nord.TEXT_MUTED))
            )
        if part is options and part:
            # A small header, so the pills read as the choices to pick from.
            controls.append(
                ft.Text(
                    "Options",
                    size=12,
                    weight=ft.FontWeight.W_600,
                    color=Nord.TEXT_MUTED,
                )
            )
        controls += [get_help_line(line, is_checkbox=has_on) for line in part]
    return caption, controls


def get_help_button(setting_key):
    """
    A small "?" button that opens a dialog showing what the setting does (see "SETTING_HELP").
    """
    help_info = SETTING_HELP[setting_key]

    def open_full_size(e):
        """
        The picture alone, as big as the window, where scrolling or pinching zooms it and dragging moves it. In the help dialog itself, scrolling has to scroll. "Back" goes back to the help.
        """
        page = e.page
        went_back = []

        # "Back", Escape or a click outside the picture all go back to the help, once.
        def go_back(e):
            if not went_back:
                went_back.append(True)
                open_help(e)

        full_size = ft.AlertDialog(
            title=ft.Text(
                "Scroll or pinch to zoom in, and drag to move the picture.",
                size=14,
                color=Nord.TEXT_MUTED,
            ),
            content=ft.InteractiveViewer(
                content=ft.Image(
                    src=f"help/{help_info['image']}",
                    width=(page.width or 1200) - 120,
                    height=(page.height or 800) - 220,
                    fit=ft.ImageFit.CONTAIN,
                ),
                min_scale=1,
                max_scale=6,
            ),
            inset_padding=ft.padding.all(20),
            actions=[
                ft.TextButton(
                    "Back",
                    style=ft.ButtonStyle(color=Nord.TEXT_BRIGHT),
                    on_click=lambda e: page.close(full_size),
                )
            ],
            actions_alignment=ft.MainAxisAlignment.END,
            on_dismiss=go_back,
        )
        page.close(e.control.data)
        page.open(full_size)

    def open_help(e):
        # As wide as a Bootstrap container (1140 px) when the window has room, so the picture can be seen. On a smaller window, a little narrower than it.
        width = min(HELP_DIALOG_WIDTH, (e.page.width or HELP_DIALOG_WIDTH) - 80)
        # Clicking the picture shows it full size (see "open_full_size"). Its "data" is set to the dialog below, which it closes.
        picture_button = ft.Container(
            content=ft.Stack(
                [
                    ft.Image(src=f"help/{help_info.get('image')}", width=width),
                    ft.Container(
                        content=ft.Icon(ft.Icons.ZOOM_OUT_MAP, color="white", size=20),
                        bgcolor="#99000000",
                        padding=6,
                        border_radius=6,
                        right=10,
                        top=10,
                    ),
                ]
            ),
            # No tooltip: it covered the picture and caught the click. The zoom icon and the line under the picture say it can be clicked.
            on_click=open_full_size,
        )
        caption, lines = get_help_lines(help_info)
        picture = []
        if help_info.get("image"):
            picture.append(picture_button)
            # What the picture shows, right under it, small, so it doesn't mix with what the setting does.
            # The caption and the source line sit close together, as one block.
            under_picture = []
            if caption:
                under_picture.append(
                    ft.Text(
                        spans=[
                            ft.TextSpan(
                                "In the picture: ",
                                ft.TextStyle(weight=ft.FontWeight.BOLD),
                            ),
                            ft.TextSpan(caption.removeprefix("In the picture: ")),
                        ],
                        size=13,
                        color=Nord.TEXT_MUTED,
                    )
                )
            # Where the picture's pages are from, so they can be tried in the app.
            under_picture.append(
                ft.Text(
                    (f"From {help_info['source']}. " if help_info.get("source") else "")
                    + "Click the picture to see it at full size.",
                    size=12,
                    color=Nord.TEXT_MUTED,
                    italic=True,
                )
            )
            picture.append(ft.Column(under_picture, spacing=3))
            picture.append(ft.Container(height=4))
        dialog = ft.AlertDialog(
            # The title, and an X at its right that closes the help, where a window's close button is.
            title=ft.Row(
                [
                    ft.Text(
                        help_info["title"], weight=ft.FontWeight.W_600, expand=True
                    ),
                    ft.IconButton(
                        icon=ft.Icons.CLOSE,
                        icon_color=Nord.TEXT_BRIGHT,
                        tooltip=Nord.tooltip("Close"),
                        on_click=lambda e: e.page.close(dialog),
                    ),
                ]
            ),
            content=ft.Column(
                [*picture, *lines],
                tight=True,
                spacing=12,
                # Always shown: the picture fills the first screen, so without it the text below could go unnoticed.
                scroll=ft.ScrollMode.ALWAYS,
                width=width if help_info.get("image") else 640,
            ),
        )
        picture_button.data = dialog
        e.page.open(dialog)

    return ft.IconButton(
        icon=ft.Icons.HELP_OUTLINE,
        icon_size=18,
        icon_color=Nord.TEXT_MUTED,
        tooltip=Nord.tooltip("What does this do?"),
        on_click=open_help,
        # Which setting it explains (for the tests).
        data=setting_key,
    )
