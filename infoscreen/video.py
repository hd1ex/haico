import subprocess
import sys
from pathlib import Path

from haico import settings

VIDEO_EXTENSIONS = ('.avi', '.flv', '.m4v', '.mkv', '.mov', '.mp4', '.mpeg',
                    '.mpg', '.ts', '.webm', '.wmv')


def is_video(file: str) -> bool:
    return Path(file).suffix.lower() in VIDEO_EXTENSIONS


def needs_conversion(file: Path) -> bool:
    """Return False if the video already is H.264 in a mp4/mov container."""
    if file.suffix.lower() not in ('.mov', '.mp4'):
        return True

    result = subprocess.run(
        ['ffprobe', '-v', 'error', '-select_streams', 'v:0',
         '-show_entries', 'stream=codec_name,pix_fmt',
         '-of', 'default=noprint_wrappers=1:nokey=1', file],
        check=True, capture_output=True, text=True)
    return result.stdout.split() != ['h264', 'yuv420p']


def convert_video(file: Path) -> Path:
    """
    Convert the video to H.264 with at most 30 fps.
    The original file is kept.
    :return: path of the converted file
    """
    target = file.with_name(file.name + '.mp4')
    temporary = file.with_name(file.name + '.tmp')

    subprocess.run(
        ['nice', 'ffmpeg', '-v', 'error', '-nostdin', '-y', '-i', file,
         '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-fpsmax', '30',
         '-c:a', 'aac', '-movflags', '+faststart', '-f', 'mp4', temporary],
        check=True)
    temporary.rename(target)

    return target


def start_video_conversion():
    """Run the convert_videos command without waiting for it."""
    subprocess.Popen([sys.executable, 'manage.py', 'convert_videos'],
                     cwd=settings.BASE_DIR)
