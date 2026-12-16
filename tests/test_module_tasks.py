from __future__ import annotations

import asyncio
import logging

import pytest

from fearModule import Module


class TaskTestModule(Module):
    name = "TaskTestModule"

    def on_load(self) -> None:
        pass


def make_module() -> TaskTestModule:
    return TaskTestModule(client=object())


def test_create_task_tracks_task_until_completion() -> None:
    async def scenario() -> None:
        module = make_module()
        started = asyncio.Event()
        release = asyncio.Event()

        async def worker() -> str:
            started.set()
            await release.wait()
            return "finished"

        task = module.create_task(worker(), name="tracked-worker")

        assert task.get_name() == "tracked-worker"
        assert task in module._tasks

        await started.wait()
        release.set()
        assert await task == "finished"
        await asyncio.sleep(0)

        assert task not in module._tasks

    asyncio.run(scenario())


def test_create_task_logs_unhandled_exception(caplog: pytest.LogCaptureFixture) -> None:
    async def scenario() -> None:
        module = make_module()

        async def worker() -> None:
            raise ValueError("background failure")

        with caplog.at_level(logging.ERROR, logger=TaskTestModule.name):
            task = module.create_task(worker(), name="failing-worker")
            with pytest.raises(ValueError, match="background failure"):
                await task
            # Task callbacks run on the next event-loop iteration.
            await asyncio.sleep(0)

        assert task not in module._tasks
        assert (
            "Background task 'failing-worker' in module TaskTestModule failed"
            in caplog.text
        )
        assert "background failure" in caplog.text

    asyncio.run(scenario())


def test_create_task_without_running_loop_closes_coroutine() -> None:
    module = make_module()

    async def worker() -> None:
        pass

    coro = worker()
    with pytest.raises(RuntimeError, match="requires a running event loop"):
        module.create_task(coro)

    assert coro.cr_frame is None


def test_cancel_tasks_async_waits_for_task_cleanup() -> None:
    async def scenario() -> None:
        module = make_module()
        started = asyncio.Event()
        cleanup_started = asyncio.Event()
        cleanup_finished = asyncio.Event()

        async def worker() -> None:
            started.set()
            try:
                await asyncio.Event().wait()
            finally:
                cleanup_started.set()
                await asyncio.sleep(0)
                cleanup_finished.set()

        task = module.create_task(worker(), name="cleanup-worker")
        await started.wait()

        await module.cancel_tasks_async()

        assert task.cancelled()
        assert cleanup_started.is_set()
        assert cleanup_finished.is_set()
        assert not module._tasks

    asyncio.run(scenario())


def test_on_unload_async_drains_module_tasks() -> None:
    async def scenario() -> None:
        module = make_module()
        cleanup_finished = asyncio.Event()

        async def worker() -> None:
            try:
                await asyncio.Event().wait()
            finally:
                await asyncio.sleep(0)
                cleanup_finished.set()

        task = module.create_task(worker(), name="unload-worker")
        await asyncio.sleep(0)

        await module.on_unload_async()

        assert task.cancelled()
        assert cleanup_finished.is_set()
        assert not module._tasks

    asyncio.run(scenario())


def test_on_unload_requests_synchronous_cancellation() -> None:
    async def scenario() -> None:
        module = make_module()
        started = asyncio.Event()

        async def worker() -> None:
            started.set()
            await asyncio.Event().wait()

        task = module.create_task(worker())
        await started.wait()

        module.on_unload()
        assert task.cancelling() == 1

        with pytest.raises(asyncio.CancelledError):
            await task
        await asyncio.sleep(0)
        assert not module._tasks

    asyncio.run(scenario())
