import asyncio
import os
import sys
from configparser import ConfigParser
from importlib import import_module
from pathlib import Path

import psutil
from pyrogram import Client
from pyrogram.raw import functions
from pyrogram.raw.all import layer
from pyrogram.types import Message


class UserBot(Client):
    deployment: str = "Deployment information is loading."

    def __init__(self, version='0.0.0'):
        self.bio = None
        self.version = version
        config_file = "config/userbot.ini"

        self.config = ConfigParser()
        self.config.read(config_file)

        super().__init__(
            'userbot',
            api_id=self.config.get('pyrogram', 'api_id'),
            api_hash=self.config.get('pyrogram', 'api_hash'),
            app_version=self.version,
            workdir="./config",
        )

    def load_plugins(self) -> None:
        """Import each plugin module so its decorators register with this client."""
        plugin_dir = Path(__file__).parent / "plugins"
        count = 0
        for path in sorted(plugin_dir.rglob("*.py")):
            if path.name == "__init__.py":
                continue
            module = ".".join(path.relative_to(plugin_dir).with_suffix("").parts)
            import_module(f"userbot.plugins.{module}")
            count += 1
        print(f"Loaded {count} plugin modules from userbot/plugins.", flush=True)

    async def start(
        self, *, use_qr: bool = False, except_ids: list[int] | None = None
    ) -> "UserBot":
        """Start Kurigram and restore the restart notification."""
        from userbot import START_TIME
        from userbot.helpers.deployment import deployment_report

        await super().start(use_qr=use_qr, except_ids=except_ids)

        restart_reply_details = super().search_messages("me", query="#userbot_restart")
        async for x in restart_reply_details:
            _, chat_id, message_id = x.text.split(", ")
            
            try:
                await super().edit_message_text(
                    int(chat_id), int(message_id), "`Userbot Restarted!`"
                )

                await super().delete_messages("me", x.id)
            except Exception as c_e:
                print(c_e)
            
            break

        # await self.load_bio()

        me = await self.get_me()
        self.deployment = await asyncio.to_thread(deployment_report, START_TIME)
        print(f"{self.__class__.__name__} v{self.version} (Layer {layer}) started on @{me.username}.\n"
              f"Hi!")
        return self

    async def load_bio(self):
        my_chat = await self.get_chat('self')
        self.bio = my_chat.description

    # async def unload_bio(self):
    #     await self.send(functions.account.UpdateProfile(
    #         about=self.bio
    #     ))

    async def stop(self, block: bool = True, clear_handlers: bool = True) -> "UserBot":
        """Stop Kurigram and its handlers."""
        # await self.unload_bio()

        await super().stop(block=block, clear_handlers=clear_handlers)
        print(f"{self.__class__.__name__} v{self.version} Stopped. Bye.")
        return self

    async def restart(self, *args, git_update=False, pip=False):
        await self.stop()

        try:
            c_p = psutil.Process(os.getpid())
            for handler in c_p.open_files() + c_p.connections():
                os.close(handler.fd)
        except Exception as c_e:
            print(c_e)

        if git_update:
            os.system("git reset --hard")
            os.system("git pull")
        if pip:
            os.system("pip install -U -r requirements.txt")

        os.execl(sys.executable, sys.executable, "-m", self.__class__.__name__.lower())
        sys.exit()

    @staticmethod
    async def extract_command_text(message: Message, error_message=None):
        """
        Extracts the command text. Either command params passed to the message
        or replied to message text.
        """
        if not error_message:
            error_message = 'No input text provided'

        cmd = message.command

        command_text = ""
        if len(cmd) > 1:
            command_text = " ".join(cmd[1:])
        elif message.reply_to_message and len(cmd) == 1:
            command_text = message.reply_to_message.text
        elif not message.reply_to_message and len(cmd) == 1:
            await message.edit(error_message)
            await asyncio.sleep(2)
            await message.delete()
            return

        return command_text
