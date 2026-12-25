"""Cancellation is scoped to a single desktop generation request and its own child."""
from contextvars import ContextVar
import subprocess
import threading


class Cancelled(Exception):
    pass


current = ContextVar('generation', default=None)


class Generation:
    def __init__(self):
        self.lock = threading.Lock()
        self.cancelled = False
        self.finished = False
        self.child = None
        self.template_recopy = None

    def cancel(self):
        with self.lock:
            if self.finished or self.cancelled:
                return False
            if self.child is not None and self.child.poll() is None:
                self.child.kill()
            self.cancelled = True
            return True

    def finish(self):
        """Once the new draft is committed, a late click must not report cancellation."""
        with self.lock:
            if self.cancelled:
                raise Cancelled()
            self.finished = True

    def __enter__(self):
        self.token = current.set(self)
        return self

    def __exit__(self, *exc):
        current.reset(self.token)


def check():
    job = current.get()
    if job and job.cancelled:
        raise Cancelled()


def run(cmd, *, input, timeout, **options):
    """Keep a handle only to the writer or clipboard helper started for this request."""
    job = current.get()
    if job is None:
        return subprocess.run(cmd,input=input,timeout=timeout,**options)
    with job.lock:
        check()
        child = job.child = subprocess.Popen(cmd,stdin=subprocess.PIPE,**options)
    try:
        with child:
            try:
                stdout,stderr = child.communicate(input,timeout=timeout)
            except subprocess.TimeoutExpired:
                child.kill()
                child.communicate()
                raise
    finally:
        with job.lock:
            job.child = None
            check()
    return subprocess.CompletedProcess(cmd,child.returncode,stdout,stderr)
