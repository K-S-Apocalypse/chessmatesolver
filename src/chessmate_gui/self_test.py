"""Smoke test for the shipped executable, without an external Python installation."""
from time import monotonic, sleep

from chessmate.legal import Status


def check_installation(app):
    def wait():
        deadline = monotonic() + 30
        while app.jobs.future is not None:
            if monotonic() > deadline:
                raise TimeoutError("后台任务未结束")
            app.root.update()
            sleep(.01)

    if len(app.library) != 54 or app.difficulty_enabled.get():
        raise RuntimeError("请检查打包题库和评分默认值")
    app.library_box.current(19)
    app.choose()
    app.go.invoke()
    wait()
    if app.root_mate_in != 3 or app.rating is not None or len(app.frames) != 6:
        raise RuntimeError("题库求解失败")
    app.jump(1)
    app.rating_toggle.invoke()
    wait()
    if not app.rating or not app.rating.complete or app.rating.lichess_rating is None:
        raise RuntimeError("完整评分不可用")
    app.rating_toggle.invoke()
    if app.rating is not None or app.index != 1:
        raise RuntimeError("停止评分后未保留回放位置")
    app.reply.set("Kh6")
    app.vary()
    wait()
    app.jump(3)
    if len(app.frames) != 4 or app.frames[app.index].state != Status.CHECKMATE:
        raise RuntimeError("防守分支未回放至将杀")
    app.fen.set("Ke5 Qd1 | Kh7 | w")
    app.go.invoke()
    wait()
    if app.root_mate_in != 3 or app.frames[-1].state != Status.CHECKMATE:
        raise RuntimeError("坐标输入求解失败")
