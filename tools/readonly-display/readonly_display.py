"""Offline fixtures use the same read-only validator as the backend module."""

from backend.app.core.readonly_display import readonly_display

__all__ = ["readonly_display"]
