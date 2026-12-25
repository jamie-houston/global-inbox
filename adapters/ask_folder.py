"""The folder between `gi` and the page for the open internet (`ask/`), on the hub. `in/` is ours, and the page's user
only reads it. `out/` is the page's: whoever breaks in there can put anything in it, a link in place of a folder too. So each folder is opened from the
one above it and each file from its folder, no link is followed, and there is a limit to what is read."""
import contextlib
import json
import os
import stat

ANSWERS, PICTURE = 10_000_000, 10_000_000  # bytes


class Folder:
    def __init__(self, path):
        self.path = path

    @contextlib.contextmanager
    def inside(self, *names):
        """A folder, by its handle."""
        fd = os.open(self.path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            for name in names:
                above, fd = fd, os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
                os.close(above)
            yield fd
        finally:
            os.close(fd)

    def read(self, limit, name, *folders):
        """A plain file's bytes; None if it isn't there. Anything else in its place raises OSError."""
        try:
            with self.inside(*folders) as at:
                fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=at)
        except FileNotFoundError:
            return None
        with open(fd, "rb") as f:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_size > limit:
                raise OSError("not a plain file, or too big")
            return f.read(limit)

    def put(self, name, text):
        """Write one of ours beside it and move it into place, if it says something else than the one there."""
        data = text.encode()
        with self.inside("in") as at:
            if os.fstat(at).st_uid != os.geteuid():
                raise OSError("`in` is somebody else's")
            with contextlib.suppress(OSError):
                if self.read(len(data) + 1, name, "in") == data:
                    return
            with contextlib.suppress(FileNotFoundError):
                os.unlink(f"{name}.new", dir_fd=at)  # left by a crash
            with open(os.open(f"{name}.new", os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=at), "wb") as f:
                os.fchmod(f.fileno(), 0o644)  # the page's user reads it; who else gets to the folder is the folder's to say
                f.write(data)
                f.flush()
                os.fsync(f.fileno())
            os.replace(f"{name}.new", name, src_dir_fd=at, dst_dir_fd=at)

    def answers(self):
        """The answers as the page wrote them, not looked at yet."""
        data = self.read(ANSWERS, "answers.json", "out")
        try:
            return json.loads(data) if data else {}
        except (ValueError, RecursionError) as e:
            raise OSError("answers.json doesn't read") from e

    def picture(self, name):
        """Its bytes if they begin as a JPEG's do. They are never opened here."""
        data = self.read(PICTURE, f"{name}.jpg", "out", "pictures")
        return data if data and data.startswith(b"\xff\xd8\xff") else None
