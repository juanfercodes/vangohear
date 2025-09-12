"""Logging configuration for vangohear."""

import logging
import sys
from pathlib import Path
from datetime import datetime
from typing import Optional
from rich.logging import RichHandler
from rich.console import Console

def setup_logging(level: str = "INFO", log_file: Optional[Path] = None) -> None:
    """
    Set up logging configuration.
    
    Args:
        level: Logging level (DEBUG, INFO, WARNING, ERROR)
        log_file: Optional path to log file
    """
    # Create logs directory if needed
    if log_file:
        log_file.parent.mkdir(parents=True, exist_ok=True)
    
    # Configure root logger
    root_logger = logging.getLogger()
    root_logger.setLevel(level)
    
    # Remove existing handlers
    for handler in root_logger.handlers[:]:
        root_logger.removeHandler(handler)
    
    # Console handler with Rich
    console_handler = RichHandler(
        console=Console(stderr=True),
        rich_tracebacks=True,
        tracebacks_show_locals=True,
        markup=True,
        show_time=True,
        show_path=False,
    )
    console_handler.setLevel(level)
    console_format = logging.Formatter("%(message)s", datefmt="[%X]")
    console_handler.setFormatter(console_format)
    root_logger.addHandler(console_handler)
    
    # File handler if specified
    if log_file:
        file_handler = logging.FileHandler(log_file, encoding='utf-8')
        file_handler.setLevel(logging.DEBUG)  # Always log everything to file
        file_format = logging.Formatter(
            '%(asctime)s - %(name)s - %(levelname)s - %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )
        file_handler.setFormatter(file_format)
        root_logger.addHandler(file_handler)
    
    # Configure specific loggers
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    logging.getLogger("asyncio").setLevel(logging.WARNING)
    
    # Log startup
    logger = logging.getLogger(__name__)
    logger.debug(f"Logging initialized at {level} level")
    if log_file:
        logger.debug(f"Logging to file: {log_file}")

def get_logger(name: str) -> logging.Logger:
    """
    Get a logger instance.
    
    Args:
        name: Logger name (usually __name__)
    
    Returns:
        Logger instance
    """
    return logging.getLogger(name)

class ProgressLogger:
    """Logger for progress tracking with rich output."""
    
    def __init__(self, name: str):
        self.logger = logging.getLogger(name)
        self.console = Console()
        
    def start_task(self, task: str) -> None:
        """Log task start."""
        self.logger.info(f"Starting: {task}")
        self.console.print(f"[cyan]▶[/cyan] {task}")
    
    def complete_task(self, task: str) -> None:
        """Log task completion."""
        self.logger.info(f"Completed: {task}")
        self.console.print(f"[green]✓[/green] {task}")
    
    def error_task(self, task: str, error: str) -> None:
        """Log task error."""
        self.logger.error(f"Failed: {task} - {error}")
        self.console.print(f"[red]✗[/red] {task}: {error}")
    
    def progress(self, message: str, current: int, total: int) -> None:
        """Log progress."""
        percentage = (current / total) * 100 if total > 0 else 0
        self.logger.debug(f"{message}: {current}/{total} ({percentage:.1f}%)")
        self.console.print(f"[yellow]⟳[/yellow] {message}: {current}/{total} ({percentage:.1f}%)")