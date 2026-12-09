#!/usr/bin/env python3
"""
Shrinks photos for the web by turning them into WebP files.

Usage:
    pip install pillow
    python optimize_images.py folder     # or any other folder of photos and videos
    python optimize_images.py folder --max-width 1400 --quality 75

For every .jpg, .jpeg, .png, .mp4, .gif, etc. it writes a .webp or .webm file next to it. Your
originals are left alone.
"""
import argparse
import os
import shutil
import subprocess
import sys

try:
    from PIL import Image
except ImportError:
    sys.exit("Pillow is missing. Run:  pip install pillow")

IMAGE_EXT = (".jpg", ".jpeg", ".png")
VIDEO_EXT = (".mov", ".mkv", ".avi", ".webm", ".mp4", ".m4v")


def has_ffmpeg():
    return shutil.which("ffmpeg") is not None


def to_webp(source, target, max_width, quality):
    image = Image.open(source)
    keeps_alpha = image.mode in ("RGBA", "LA") or "transparency" in image.info
    image = image.convert("RGBA" if keeps_alpha else "RGB")
    if image.width > max_width:
        height = round(image.height * max_width / image.width)
        image = image.resize((max_width, height), Image.LANCZOS)
    image.save(target, "WEBP", quality=quality, method=6)


def gif_to_webp(source, target, max_width, quality):
    image = Image.open(source)
    frames = []
    durations = []
    for index in range(getattr(image, "n_frames", 1)):
        image.seek(index)
        frame = image.convert("RGBA")
        if frame.width > max_width:
            height = round(frame.height * max_width / frame.width)
            frame = frame.resize((max_width, height), Image.LANCZOS)
        frames.append(frame)
        durations.append(image.info.get("duration", 100))
    frames[0].save(target, "WEBP", save_all=True, append_images=frames[1:], duration=durations, loop=image.info.get("loop", 0), quality=quality, method=6)


def run_ffmpeg(args):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error"] + args, check=True)


def gif_to_video(source, base, max_width, crf):
    scale = "scale='min(%d,iw)':-2" % max_width
    run_ffmpeg(["-i", source, "-movflags", "+faststart", "-pix_fmt", "yuv420p", "-vf", scale, "-c:v", "libx264", "-crf", str(crf), "-preset", "slow", "-an", base + ".mp4"])
    run_ffmpeg(["-i", source, "-vf", scale, "-c:v", "libvpx-vp9", "-crf", str(crf + 8), "-b:v", "0", "-an", base + ".webm"])


def video_compress(source, base, max_width, crf):
    scale = "scale='min(%d,iw)':-2" % max_width
    run_ffmpeg(["-i", source, "-movflags", "+faststart", "-pix_fmt", "yuv420p", "-vf", scale, "-c:v", "libx264", "-crf", str(crf), "-preset", "slow", "-c:a", "aac", "-b:a", "96k", base + ".web.mp4"])
    run_ffmpeg(["-i", source, "-vf", scale, "-c:v", "libvpx-vp9", "-crf", str(crf + 8), "-b:v", "0", "-c:a", "libopus", "-b:a", "96k", base + ".web.webm"])


def video_poster(source, target, max_width, quality):
    run_ffmpeg(["-i", source, "-frames:v", "1", "-vf", "scale='min(%d,iw)':-2" % max_width, target])
    to_webp(target, target, max_width, quality)


def check_ico(source):
    image = Image.open(source)
    sizes = sorted(image.info.get("sizes", {image.size}))
    return sizes


def size_kb(path):
    return os.path.getsize(path) / 1024


def main():
    parser = argparse.ArgumentParser(description="Convert images, GIFs, videos and check ICO files for the web.")
    parser.add_argument("folder", nargs="?", default="images")
    parser.add_argument("--max-width", type=int, default=1600, help="shrink anything wider than this (default 1600)")
    parser.add_argument("--quality", type=int, default=80, help="WebP quality 1 to 100 (default 80)")
    parser.add_argument("--video-width", type=int, default=1280, help="max video width (default 1280)")
    parser.add_argument("--crf", type=int, default=28, help="video quality, lower is better (default 28)")
    parser.add_argument("--gif-mode", choices=["webp", "video", "both"], default="video", help="how to convert GIFs (default video, much smaller than animated webp)")
    args = parser.parse_args()

    if not os.path.isdir(args.folder):
        sys.exit("Folder not found: %s" % args.folder)

    ffmpeg = has_ffmpeg()
    total_before = total_after = 0
    converted = 0

    for name in sorted(os.listdir(args.folder)):
        base, ext = os.path.splitext(name)
        low = ext.lower()
        source = os.path.join(args.folder, name)
        if not os.path.isfile(source):
            continue
        before = size_kb(source)
        outputs = []

        if low in IMAGE_EXT:
            target = os.path.join(args.folder, base + ".webp")
            to_webp(source, target, args.max_width, args.quality)
            outputs.append(target)

        elif low == ".gif":
            if args.gif_mode in ("webp", "both"):
                target = os.path.join(args.folder, base + ".webp")
                gif_to_webp(source, target, args.max_width, args.quality)
                outputs.append(target)
            if args.gif_mode in ("video", "both"):
                if ffmpeg:
                    gif_to_video(source, os.path.join(args.folder, base), args.video_width, args.crf)
                    outputs.append(os.path.join(args.folder, base + ".mp4"))
                    outputs.append(os.path.join(args.folder, base + ".webm"))
                    poster = os.path.join(args.folder, base + "_poster.webp")
                    video_poster(source, poster, args.max_width, args.quality)
                    outputs.append(poster)
                else:
                    print("%s: ffmpeg not found, skipped video output" % name)

        elif low in VIDEO_EXT:
            if name.endswith((".web.mp4", ".web.webm")):
                continue
            if not ffmpeg:
                print("%s: ffmpeg not found, skipped" % name)
                continue
            video_compress(source, os.path.join(args.folder, base), args.video_width, args.crf)
            outputs.append(os.path.join(args.folder, base + ".web.mp4"))
            outputs.append(os.path.join(args.folder, base + ".web.webm"))
            poster = os.path.join(args.folder, base + "_poster.webp")
            video_poster(source, poster, args.max_width, args.quality)
            outputs.append(poster)

        elif low == ".ico":
            sizes = check_ico(source)
            print("%-34s ICO kept as is, sizes: %s, %.0f KB" % (name, ", ".join("%dx%d" % s for s in sizes), before))
            if before > 50:
                print("  note: this ICO is large, a 48x48 and 32x32 only file would load faster")
            continue

        else:
            continue

        after = sum(size_kb(o) for o in outputs)
        total_before += before
        total_after += after
        converted += 1
        print("%-34s %8.0f KB  ->  %s  %6.0f KB" % (name, before, ", ".join(os.path.basename(o) for o in outputs), after))

    if converted:
        print("\nTotal %.0f KB -> %.0f KB" % (total_before, total_after))
        print("Next: use the new files in your pages, then delete the big originals.")
    else:
        print("Nothing to convert (looked for jpg, jpeg, png, gif, video and ico files).")


if __name__ == "__main__":
    main()
