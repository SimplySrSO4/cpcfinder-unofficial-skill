# SPDX-License-Identifier: MIT
"""Public JSON transport and optional last-successful-query snapshots."""
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
from tempfile import NamedTemporaryFile
from unicodedata import normalize as unicode_normalize
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


class SourceError(Exception):
    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status


def normalize(value):
    if not isinstance(value, str):
        return ""
    return " ".join(unicode_normalize("NFKC", value).casefold().split())


class PublicData:
    def __init__(self, timeout, cache_dir):
        self.timeout = timeout
        self.cache_dir = Path(cache_dir).expanduser() if cache_dir else None
        self.responses = {}

    def read(self, url, accept):
        try:
            request = Request(url, headers={"Accept": accept, "User-Agent": "cpcfinder-unofficial-skill/1.0"})
            with urlopen(request, timeout=self.timeout) as response:
                return response.read()
        except HTTPError as err:
            raise SourceError(f"HTTP {err.code}", err.code) from None
        except (URLError, OSError) as err:
            raise SourceError(f"网络请求失败（{getattr(err, 'reason', err)}）") from None

    def get(self, url):
        if url not in self.responses:
            try:
                self.responses[url] = json.loads(self.read(url, "application/json"))
            except (UnicodeError, ValueError):
                raise SourceError("来源未返回有效 JSON") from None
        return self.responses[url]

    def finalize(self, args, result):
        result["checked_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        if not self.cache_dir:
            return
        query = {k: v for k, v in vars(args).items() if k not in ("timeout", "cache_dir")
                 and (k not in ("city", "level") or v is not None)}
        key = sha256(json.dumps(query, sort_keys=True).encode()).hexdigest()
        path = self.cache_dir / (key + ".json")
        cpc = result.get("cpcfinder", {})
        if (
            "records_error" in cpc or any(
                result.get(source, {}).get("status") in {"unavailable", "incomplete"}
                for source in ("school_scope", "cpcfinder", "lanqiao")
            )
        ):
            try:
                result["previous_snapshot"] = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                pass
            return

        temporary = None
        try:
            self.cache_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
            with NamedTemporaryFile(dir=self.cache_dir, mode="w", encoding="utf-8", delete=False) as file:
                temporary = Path(file.name)
                json.dump(result, file, ensure_ascii=False)
            temporary.replace(path)
        except OSError:
            result["cache_warning"] = "本地查询快照写入失败"
        finally:
            if temporary is not None:
                try:
                    temporary.unlink(missing_ok=True)
                except OSError:
                    pass
