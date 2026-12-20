"""Shared chat transcript and cancellable model requests."""

import queue
import threading
import time
from tkinter import messagebox

from . import planner, voice
from .guidance import ERROR, Guidance


class Chat:
    def dictate(self):
        self.cancel()
        token = self.epoch
        if (
            not messagebox.askokcancel(
                "Windows 음성 입력",
                "Windows 음성 입력(Win+H)을 열까요? 음성은 Microsoft 온라인 음성 인식으로 전송될 수 있습니다.\n받아쓰기를 끝낸 뒤 내용을 확인하고 직접 전송하세요.",
                parent=self.window,
                default="cancel",
            )
            or token != self.epoch
        ):
            return
        self.entry.focus_set()

        def launch():
            if token != self.epoch:
                return
            try:
                voice.start(self.entry)
                self.status.set(
                    "Windows 음성 입력을 요청했습니다. 받아쓰기를 마치고 내용을 확인하세요."
                )
            except RuntimeError as exc:
                self.status.set(f"{exc} 입력란에서 직접 Win+H를 눌러도 됩니다.")

        self.window.after(200, launch)

    def transcript(self):
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        self.log.tag_configure(
            "speaker", foreground="#165BD8", font=("Malgun Gothic", -14, "bold")
        )
        self.log.configure(state="disabled")
        if not self.memory.history():
            self.note(
                "도깨비",
                "무엇을 도와드릴까요? 질문을 입력하거나 음성 입력을 눌러 보세요.",
            )
        for line in self.memory.history():
            self.note("나" if line["role"] == "user" else "도깨비", line["content"])

    def note(self, who, text):
        self.log.configure(state="normal")
        self.log.insert("end", who + "    ", "speaker")
        self.log.insert("end", text + "\n\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    def run(self, query, work, accept, timeout=12):
        token = self.epoch
        limit = time.monotonic() + timeout
        out = queue.Queue()

        def worker():
            try:
                if token == self.epoch:
                    out.put(self.route(query, work))
            except Exception:  # noqa: BLE001 - private provider errors
                out.put(Guidance(ERROR, []))

        def poll():
            if token != self.epoch:
                return
            if time.monotonic() >= limit:
                self.invalidate()
                self.status.set(
                    "시간이 지났습니다. 화면을 직접 확인하세요. 자동으로 다시 실행하지 않습니다."
                )
            elif out.empty():
                self.window.after(60, poll)
            else:
                answer = out.get()
                if answer.text == ERROR:
                    self.status.set(
                        "응답을 확인할 수 없습니다. 창 또는 모델 연결을 확인하세요."
                    )
                else:
                    accept(answer)

        threading.Thread(target=worker, daemon=True).start()
        poll()

    def chat(self, suggest=False):
        from .conversation import reply

        self.cancel()
        text = self.text.get().strip()
        if not text or len(text) > 1800:
            self.status.set("질문을 1~1800자 이내로 입력하세요.")
            return
        try:
            server = planner.endpoint()
        except (KeyError, ValueError):
            self.status.set(
                "모델 연결 설정이 필요합니다. 직접 입력한 작업은 모델 없이 계획 확인이 가능합니다."
            )
            return
        history = self.memory.history()[-8:]
        token = self.epoch
        if not messagebox.askokcancel(
            "대화 전송 확인",
            f"{server.base}\n모델 {server.model}\n질문과 이전 대화 {len(history)}개를 보낼까요?\n화면이나 저장된 메모는 자동 첨부하지 않습니다.",
            parent=self.window,
        ):
            return
        if token != self.epoch:
            return
        self.status.set("답변을 기다립니다. 화면 조작은 하지 않습니다.")
        failure = []

        def work():
            if token != self.epoch:
                return Guidance(ERROR, [])
            try:
                return Guidance(reply(server, history, text, suggest=suggest), [])
            except ValueError as exc:
                failure.append(True)
                return Guidance(str(exc), [])

        def accept(answer):
            if failure:
                self.status.set(answer.text)
                return
            self.memory.add("user", text)
            self.memory.add("assistant", answer.text)
            self.note("나", text)
            self.note("초안" if suggest else "도깨비", answer.text)
            self.text.set(answer.text.replace("\n", " → ") if suggest else "")
            self.status.set(
                "실행하지 않았습니다. 초안을 검토한 후 계획 확인을 누르세요."
                if suggest
                else "대화만 진행했습니다. 다음 질문을 입력하세요."
            )

        self.run(text, work, accept, timeout=32)

    def clear(self):
        if not messagebox.askyesno(
            "대화 지우기",
            "진행 중인 요청과 클릭 승인이 취소됩니다. 대화 기록을 지울까요? 저장한 입력은 유지됩니다.",
            parent=self.window,
            default="no",
        ):
            return
        self.cancel()
        self.memory.clear_chat()
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        self.log.configure(state="disabled")
        self.status.set("이 창의 대화를 지웠습니다. 따로 저장한 메모는 유지됩니다.")
