"""日志配置"""

import logging
import sys
from .config import LOG_LEVEL, DEBUG


def setup_logger(name: str) -> logging.Logger:
    """创建带统一格式的 logger"""
    logger = logging.getLogger(name)

    if not logger.handlers:
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(
            logging.Formatter(
                "[%(asctime)s] %(levelname)-7s %(name)s | %(message)s",
                datefmt="%Y-%m-%d %H:%M:%S",
            )
        )
        logger.addHandler(handler)

    logger.setLevel(logging.DEBUG if DEBUG else getattr(logging, LOG_LEVEL))
    logger.propagate = False
    return logger
