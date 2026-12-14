"""简单内存限流器（单进程，按 key 滑动窗口）。

适用于本地/单机演示；多实例部署时应换成 Redis 等共享存储。
"""
import time
from collections import deque

from fastapi import HTTPException


class RateLimiter:
    def __init__(self, times: int, seconds: int) -> None:
        self.times = times
        self.seconds = seconds
        self._hits: dict[str, deque[float]] = {}

    def check(self, key: str) -> None:
        now = time.time()
        bucket = self._hits.setdefault(key, deque())
        while bucket and now - bucket[0] > self.seconds:
            bucket.popleft()
        if len(bucket) >= self.times:
            raise HTTPException(status_code=429, detail="请求过于频繁，请稍后再试")
        bucket.append(now)


# 问答：每人/IP 每分钟 20 次；上传：每人每小时 10 个文件
chat_limiter = RateLimiter(times=20, seconds=60)
upload_limiter = RateLimiter(times=10, seconds=3600)
