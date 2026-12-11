from __future__ import annotations

from types import SimpleNamespace
from typing import Any, cast

from fearModule.module import Module


class FakeUser(SimpleNamespace):
    """Minimal user-client stub for unit-testing FearClient modules."""

    def __init__(self, user_id: int = 1, username: str = "fear_user") -> None:
        super().__init__(
            me=SimpleNamespace(
                id=user_id,
                username=username,
                first_name="Fear",
                is_self=True,
                is_bot=False,
            ),
            sent_messages=[],
        )


class FakeFearBot(SimpleNamespace):
    """Minimal companion-bot stub supporting HTML widgets and answers."""

    def __init__(self, owner_id: int = 1, bot_id: int = 2) -> None:
        super().__init__(
            owner_id=owner_id,
            me=SimpleNamespace(
                id=bot_id,
                username="fear_bot",
                first_name="FearBot",
                is_bot=True,
            ),
            sent_widgets=[],
            widget_answers=[],
            widget_edits=[],
        )

    async def send_widget(self, chat_id: int | str, html: str, **kwargs: Any) -> Any:
        payload = {"chat_id": chat_id, "html": html, **kwargs}
        self.sent_widgets.append(payload)
        return SimpleNamespace(
            id=len(self.sent_widgets), chat=SimpleNamespace(id=chat_id)
        )

    async def answer_widget_query(
        self, widget_query_id: str, data: str | None = None
    ) -> bool:
        self.widget_answers.append((widget_query_id, data))
        return True

    async def edit_message_widget_data(self, **kwargs: Any) -> bool:
        self.widget_edits.append(kwargs)
        return True


class FakeFearClient(SimpleNamespace):
    """Minimal FearClient stub suitable for instantiating Module subclasses."""

    def __init__(self, owner_id: int = 1, name: str = "test") -> None:
        user = FakeUser(user_id=owner_id)
        bot = FakeFearBot(owner_id=owner_id)
        super().__init__(
            name=name,
            _user=user,
            _bot=bot,
            clients=[user, bot],
            startup=False,
            restart_called=False,
            loader=SimpleNamespace(modules=[]),
            module_manager=SimpleNamespace(installed=dict),
        )
        user.fear = self
        bot.fear = self

    def restart(self) -> None:
        self.restart_called = True


class FakeMessage(SimpleNamespace):
    """In-memory message stub recording edits and replies for module tests."""

    def __init__(
        self,
        text: str = "",
        *,
        outgoing: bool = True,
        user_id: int = 1,
        chat_id: int = 100,
        is_bot: bool = False,
        message_id: int = 1,
    ) -> None:
        tokens = text.split()
        command = [tokens[0].lstrip("./!"), *tokens[1:]] if tokens else []
        super().__init__(
            id=message_id,
            text=text,
            caption=None,
            command=command,
            outgoing=outgoing,
            chat=SimpleNamespace(id=chat_id, type=SimpleNamespace(name="PRIVATE")),
            from_user=SimpleNamespace(
                id=user_id,
                first_name="User",
                is_self=outgoing,
                is_bot=is_bot,
            ),
            reply_to_message=None,
            edited_texts=[],
            replies=[],
            deleted=False,
        )

    async def edit(self, text: str, **kwargs: Any) -> FakeMessage:
        self.edited_texts.append((text, kwargs))
        self.text = text
        return self

    async def edit_text(self, text: str, **kwargs: Any) -> FakeMessage:
        return await self.edit(text, **kwargs)

    async def reply(self, text: str, **kwargs: Any) -> FakeMessage:
        msg = FakeMessage(
            text,
            outgoing=True,
            chat_id=self.chat.id,
            message_id=self.id + len(self.replies) + 1,
        )
        self.replies.append(msg)
        return msg

    async def reply_text(self, text: str, **kwargs: Any) -> FakeMessage:
        return await self.reply(text, **kwargs)

    async def answer(self, text: str, **kwargs: Any) -> FakeMessage:
        return await self.reply(text, **kwargs)

    async def delete(self) -> bool:
        self.deleted = True
        return True


def load_module_for_test[ModuleT: Module](
    module_cls: type[ModuleT],
    client: Any = None,
    *,
    settings: Any = None,
) -> ModuleT:
    """Instantiate a Module with optional FakeFearClient and run on_load()."""
    fake_client = client if client is not None else FakeFearClient()
    instance = module_cls(cast(Any, fake_client))
    settings_model = getattr(module_cls, "settings_model", None)
    if settings is not None:
        instance.settings = settings
    elif settings_model is not None:
        instance.settings = settings_model()
    instance.on_load()
    fake_client.loader.modules.append(instance)
    return instance


__all__ = [
    "FakeFearBot",
    "FakeFearClient",
    "FakeMessage",
    "FakeUser",
    "load_module_for_test",
]
