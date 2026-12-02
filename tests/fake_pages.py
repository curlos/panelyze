import numpy


def drawn_page(height=100, width=100):
    """
    A fake page with lines drawn all over it (black and white stripes), so its panels aren't left out as blank or as having nothing new.
    """
    row = ((numpy.arange(width) // 4) % 2 * 255).astype(numpy.uint8)
    return numpy.repeat(numpy.tile(row, (height, 1))[:, :, None], 3, axis=2)


def get_tiny_image():
    """
    A real 1 x 1 PNG, for tests that only need an image file to be there. Plain bytes like b"page" aren't an image, so a job skips them (see "JobView.start_job"). Bytes added after it (e.g. to make two pages different) don't stop it from opening.
    """
    import io

    from PIL import Image

    image_bytes = io.BytesIO()
    Image.new("RGB", (1, 1), "white").save(image_bytes, "PNG")
    return image_bytes.getvalue()


TINY_IMAGE = get_tiny_image()
