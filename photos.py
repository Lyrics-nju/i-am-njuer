from datetime import datetime
from hashlib import sha256
from io import BytesIO
import json

from PIL import Image, ImageOps, UnidentifiedImageError

MAX_FILE = 8 * 1024 * 1024
Image.MAX_IMAGE_PIXELS = 24_000_000


def import_photo(upload):
    raw = upload.stream.read(MAX_FILE + 1)
    if len(raw) > MAX_FILE:
        raise ValueError('每张照片最多 8 MB。')
    try:
        with Image.open(BytesIO(raw)) as source:
            if source.format not in {'JPEG', 'PNG', 'WEBP'} or source.width * source.height > Image.MAX_IMAGE_PIXELS:
                raise ValueError('请选择 JPEG、PNG 或 WebP 图片，像素数最多 2400 万。')
            taken = None
            exif = source.getexif()
            try:
                stamp = exif.get_ifd(34665).get(36867) or exif.get(36867)
                if stamp:
                    taken = datetime.strptime(stamp, '%Y:%m:%d %H:%M:%S').date()
            except (ValueError, TypeError, AttributeError, OSError):
                pass
            image = ImageOps.exif_transpose(source).convert('RGB')
            image.thumbnail((2000, 2000))
            out = BytesIO()
            image.save(out, 'JPEG', quality=86, optimize=True)
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError) as exc:
        raise ValueError('照片无法读取，请选择有效的图片。') from exc
    data = out.getvalue()
    return data, sha256(data).hexdigest(), taken


def signature(data):
    with Image.open(BytesIO(data)) as image:
        pixels = list(image.convert('L').resize((9, 8)).getdata())
    return sum((pixels[i] > pixels[i + 1]) << (i - i // 9) for i in range(71) if i % 9 != 8)


def suggest(conn, data):
    with Image.open(BytesIO(data)) as image:
        pixels = list(image.resize((32, 32)).getdata())
    labels = []
    if sum(max(rgb) < 58 for rgb in pixels) >= 720:
        labels.append('夜色')
    if sum(r >= 135 and r > g * 1.28 and g > b * 1.13 for r, g, b in pixels) >= 300:
        labels.append('夕阳晚霞')
    if sum(min(rgb) > 205 and max(rgb) - min(rgb) < 24 for rgb in pixels) >= 720:
        labels.append('雪景')
    candidates = {}
    own_hash = signature(data)
    for ident, blob in conn.execute("""
        SELECT landmark_id,image FROM Proposal
        WHERE status='approved' AND allow_reference=1 AND image IS NOT NULL AND landmark_id IS NOT NULL
    """):
        distance = (signature(blob) ^ own_hash).bit_count()
        if distance <= 10:
            candidates[ident] = min(candidates.get(ident, 65), distance)
    return json.dumps({'places': sorted(candidates, key=candidates.get)[:3], 'scenes': labels}, ensure_ascii=False)
