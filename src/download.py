"""Download the public extracts and check their fingerprint.

The reference is the 4TU.ResearchData deposit (doi 10.4121/uuid:500573e6-accc-4b0c-9576-aa5468b10cee).
The files come from public copies pinned to one commit; the SHA-256 guarantees that they never change silently.
"""
import hashlib
import io
import sys
import urllib.request
import zipfile

from .config import RAW

GH = "https://raw.githubusercontent.com"
VINST = (f"{GH}/juhijj/BPIC-2013-Volvo-IT-Belgium-root--cause-analysis-of-ping-pong-Behaviour/"
         "7c6314f5f6e1d41caa1e1a69cfec8dc507f6d763")
SOURCES = {
    "vinst_incidents.csv": (f"{VINST}/VINST%20cases%20incidents.csv",
                            "8d28fe4edbe0f9a53e4f085016ad535b7ea5c2294b74253d147cc5da65f737c4"),
    "bpic2013_incidents.xes.gz": (f"{GH}/DogukanDG/bpic2013-to-simod-csv/3e49989b7830f97b0cb7e44fd185656d85f31d7f/"
                                  "BPI_Challenge_2013_incidents.xes.gz",
                                  "6ec2136c607648608655802486df97a866f351668751b7ecbca51e1f8715d522"),
}
# Third copy: preprocessed log published with a research paper (doi 10.5281/zenodo.14679920, CC BY 4.0).
ZENODO = "https://zenodo.org/api/records/14679920/files/inputs.zip/content"
ZENODO_MEMBER = "real-life/BPIC_2013_incidents.csv.gz"
ZENODO_SHA = "437b16b225f8e641ebf0d045730137743f99ec7a013e3e210662780d0eb5853d"


class HttpRange(io.RawIOBase):
    """Read a remote file by ranges, to extract one member of a 148 MB archive without downloading it all."""

    def __init__(self, url):
        self.url, self.pos = url, 0
        with self._get(0, 0) as r:
            self.size = int(r.headers["Content-Range"].split("/")[1])

    def _get(self, first, last):
        request = urllib.request.Request(self.url, headers={"Range": f"bytes={first}-{last}"})
        return urllib.request.urlopen(request, timeout=60)

    def readable(self):
        return True

    def seekable(self):
        return True

    def tell(self):
        return self.pos

    def seek(self, offset, whence=0):
        self.pos = {0: 0, 1: self.pos, 2: self.size}[whence] + offset
        return self.pos

    def read(self, n=-1):
        n = self.size - self.pos if n < 0 else min(n, self.size - self.pos)
        if n <= 0:
            return b""
        with self._get(self.pos, self.pos + n - 1) as r:
            data = r.read()
        self.pos += len(data)
        return data


def check(name, data, expected):
    found = hashlib.sha256(data).hexdigest()
    if found != expected:
        raise ValueError(f"{name}: unexpected content (sha256 {found})")


def main():
    RAW.mkdir(parents=True, exist_ok=True)
    wanted = {name: sha for name, (_, sha) in SOURCES.items()} | {"zenodo_incidents.csv.gz": ZENODO_SHA}
    for name, sha in wanted.items():
        path = RAW / name
        if not path.exists():
            if name in SOURCES:
                data = urllib.request.urlopen(SOURCES[name][0], timeout=120).read()
            else:
                data = zipfile.ZipFile(HttpRange(ZENODO)).read(ZENODO_MEMBER)
            check(name, data, sha)
            path.write_bytes(data)
        else:
            check(name, path.read_bytes(), sha)
        print(f"  {name}: fingerprint checked")


if __name__ == "__main__":
    sys.exit(main())
