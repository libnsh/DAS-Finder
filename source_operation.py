"""Hard process boundary for one complete retrieval-and-parsing source attempt.

A separate spawned process is used because a Python thread cannot safely stop a
hung PDF/XML/HTML parser. The returned analysis has the same shape as
fulltext.retrieve_source(), so pipeline source ordering and continuation logic
remain unchanged.
"""
from __future__ import annotations

import multiprocessing as mp
from typing import Any

DEFAULT_SOURCE_OPERATION_TIMEOUT = 120


def _failure(candidate: dict, failure_class: str, error: str) -> dict:
    return {
        "document": None,
        "source": candidate.get("source", ""),
        "format": candidate.get("format", ""),
        "url": candidate.get("url", ""),
        "error": error,
        "http_status": None,
        "failure_class": failure_class,
        "cache_hit": False,
        "article_like": False,
        "fulltext_complete": False,
        "supplementary_material_available": False,
        "supplementary_material_links": [],
        "supplementary_material_labels": [],
        "publisher_type_raw": None,
        "publisher_type_normalised": None,
        "publisher_type_source": None,
        "publisher_type_evidence": None,
        "publisher_type_confidence": None,
        "publisher_type_conflict": False,
    }


def _worker(connection, candidate: dict, key: str) -> None:
    """Child-process entrypoint; must remain top-level for Windows spawn."""
    try:
        from fulltext import retrieve_source

        connection.send(("ok", retrieve_source(candidate, key)))
    except BaseException as exc:
        connection.send(
            (
                "error",
                f"{type(exc).__name__}: {exc}",
            )
        )
    finally:
        connection.close()


def retrieve_source_bounded(
    candidate: dict,
    key: str = "",
    *,
    timeout: int = DEFAULT_SOURCE_OPERATION_TIMEOUT,
) -> dict[str, Any]:
    """Run complete source retrieval/parsing with a hard cross-platform limit."""
    if timeout < 1:
        raise ValueError("source-operation timeout must be at least 1 second")

    context = mp.get_context("spawn")
    parent, child = context.Pipe(duplex=False)
    process = context.Process(
        target=_worker,
        args=(child, candidate, key),
        daemon=True,
        name=f"das-source-{candidate.get('source', 'unknown')}",
    )

    try:
        process.start()
        child.close()

        if parent.poll(timeout):
            try:
                kind, payload = parent.recv()
            except EOFError:
                return _failure(
                    candidate,
                    "SOURCE_OPERATION_FAILED",
                    "Source worker exited without returning an analysis.",
                )

            process.join(timeout=2)
            if process.is_alive():
                process.terminate()
                process.join(timeout=5)

            if kind == "ok":
                return payload
            return _failure(candidate, "SOURCE_OPERATION_FAILED", payload)

        process.terminate()
        process.join(timeout=5)
        if process.is_alive():
            process.kill()
            process.join(timeout=5)

        return _failure(
            candidate,
            "SOURCE_OPERATION_TIMEOUT",
            (
                f"Complete retrieval/parsing operation exceeded {timeout} "
                f"seconds for {candidate.get('source', 'unknown')}."
            ),
        )
    except BaseException as exc:
        if process.is_alive():
            process.terminate()
            process.join(timeout=5)
        return _failure(
            candidate,
            "SOURCE_OPERATION_FAILED",
            f"{type(exc).__name__}: {exc}",
        )
    finally:
        parent.close()
        try:
            child.close()
        except OSError:
            pass
