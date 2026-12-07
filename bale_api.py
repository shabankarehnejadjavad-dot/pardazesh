
import httpx


class BaleAPI:

    def __init__(self, token):
        self.base = f"https://tapi.bale.ai/bot{token}"
        self.client = httpx.Client(timeout=60)

    def call(self, method, data=None):

        try:
            response = self.client.post(
                f"{self.base}/{method}",
                json=data or {}
            )

            response.raise_for_status()
            result = response.json()

            if not result.get("ok"):
                raise RuntimeError(
                    result.get(
                        "description",
                        "خطای نامشخص بله"
                    )
                )

            return result.get("result")

        except httpx.HTTPStatusError as exc:
            raise RuntimeError(
                f"خطای HTTP: {exc.response.status_code}"
            ) from None

        except httpx.RequestError:
            raise RuntimeError(
                "ارتباط با سرور بله برقرار نشد."
            ) from None

    def updates(self, offset=None, timeout=30):

        data = {
            "timeout": timeout,
            "limit": 100
        }

        if offset is not None:
            data["offset"] = offset

        return self.call("getUpdates", data)

    def send(self, chat_id, text, keyboard=None):

        data = {
            "chat_id": chat_id,
            "text": text
        }

        if keyboard:
            data["reply_markup"] = keyboard

        return self.call("sendMessage", data)

    def send_photo(
        self,
        chat_id,
        photo,
        caption="",
        keyboard=None
    ):

        data = {
            "chat_id": chat_id,
            "photo": photo
        }

        if caption:
            data["caption"] = caption

        if keyboard:
            data["reply_markup"] = keyboard

        return self.call("sendPhoto", data)

    def answer(self, callback_id, text=""):

        data = {
            "callback_query_id": callback_id
        }

        if text:
            data["text"] = text

        return self.call("answerCallbackQuery", data)

    def close(self):
        self.client.close()
