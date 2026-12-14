"""MinerU API v4 客户端：上传 PDF → 轮询解析 → 下载结果 zip → 解析 content_list.json。"""
import io
import json
import time
import zipfile
from pathlib import Path

import httpx

from app.core.config import get_settings


class MinerUClient:
    def __init__(self) -> None:
        settings = get_settings()
        self.base = settings.mineru_api_base.rstrip("/")
        self.token = settings.mineru_api_key
        self.json_headers = {
            "Authorization": f"Bearer {self.token}",
            "Content-Type": "application/json",
        }

    def extract_pdf(
        self,
        pdf_path: Path,
        timeout_seconds: int = 900,
        poll_interval: int = 5,
        is_ocr: bool = False,
    ) -> dict:
        """上传 PDF 并等待解析完成，返回 {content_list: list, markdown: str | None}。"""
        with httpx.Client(timeout=120, follow_redirects=True) as client:
            # 1) 申请上传链接
            payload = {
                "enable_formula": True,
                "language": "auto",
                "files": [{"name": pdf_path.name, "is_ocr": is_ocr}],
            }
            resp = client.post(f"{self.base}/file-urls/batch", headers=self.json_headers, json=payload)
            resp.raise_for_status()
            body = resp.json()
            if body.get("code") != 0:
                raise RuntimeError(f"MinerU 申请上传失败：{json.dumps(body, ensure_ascii=False)[:300]}")
            batch_id = body["data"]["batch_id"]
            upload_url = body["data"]["file_urls"][0]

            # 2) PUT 上传文件
            # 注意：OSS 预签名 URL 的签名不含 Content-Type，
            # 显式带该头会触发 403 SignatureDoesNotMatch，必须不传额外头。
            with open(pdf_path, "rb") as f:
                upload = client.put(upload_url, content=f, timeout=300)
            upload.raise_for_status()

            # 3) 轮询解析结果
            start = time.time()
            while time.time() - start < timeout_seconds:
                result = client.get(
                    f"{self.base}/extract-results/batch/{batch_id}", headers=self.json_headers
                )
                result.raise_for_status()
                data = result.json()
                if data.get("code") != 0:
                    raise RuntimeError(f"MinerU 查询失败：{json.dumps(data, ensure_ascii=False)[:300]}")
                items = data.get("data", {}).get("extract_result") or data.get("data", {}).get(
                    "extract_results"
                ) or []
                if items:
                    state = items[0].get("state")
                    if state == "done":
                        zip_url = items[0].get("full_zip_url")
                        if not zip_url:
                            raise RuntimeError("MinerU 结果缺少 full_zip_url")
                        return self._download_result(client, zip_url)
                    if state == "failed":
                        raise RuntimeError(f"MinerU 解析失败：{items[0].get('err_msg')}")
                time.sleep(poll_interval)
            raise TimeoutError(f"MinerU 解析超时（>{timeout_seconds}s）")

    @staticmethod
    def _download_result(client: httpx.Client, zip_url: str) -> dict:
        resp = client.get(zip_url, timeout=180)
        resp.raise_for_status()
        with zipfile.ZipFile(io.BytesIO(resp.content)) as zf:
            names = zf.namelist()
            content_list = None
            markdown = None
            for name in names:
                if name.endswith("content_list.json"):
                    content_list = json.loads(zf.read(name).decode("utf-8"))
                elif name.endswith(".md"):
                    markdown = zf.read(name).decode("utf-8", errors="ignore")
            if content_list is None:
                raise RuntimeError(f"MinerU 结果缺少 content_list.json，包内文件：{names[:10]}")
            return {"content_list": content_list, "markdown": markdown}
