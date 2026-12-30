#!/usr/bin/python3
"""Test stand-in: red = top left, green = top right, blue = bottom left. Touches and state go to /tmp/standin.log."""
import math
import struct
import sys
import wave

from PySide6.QtCore import QObject, QUrl, Slot
from PySide6.QtGui import QGuiApplication
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtQml import QQmlApplicationEngine

QML = b"""
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
Window { visible: true; visibility: Window.FullScreen; color: "white"
  onWidthChanged: log.say("size " + width + "x" + height)
  onHeightChanged: log.say("size " + width + "x" + height)
  Rectangle { width: 200; height: 200; color: "red" }
  Rectangle { width: 200; height: 200; color: "lime"; anchors.right: parent.right }
  Rectangle { width: 200; height: 200; color: "blue"; anchors.bottom: parent.bottom }
  Button { anchors.centerIn: parent; text: "stand-in" }
  MultiPointTouchArea { anchors.fill: parent
    onPressed: p => log.say("touch " + Math.round(p[0].x) + "," + Math.round(p[0].y)) } }
"""


class Log(QObject):
    @Slot(str)
    def say(self, s):
        with open("/tmp/standin.log", "a") as f:
            f.write(s + "\n")


app = QGuiApplication(sys.argv)
log = Log()
log.say("args " + " ".join(sys.argv[1:]))
with wave.open("/tmp/tone.wav", "wb") as w:
    w.setnchannels(2), w.setsampwidth(2), w.setframerate(44100)
    w.writeframes(b"".join(struct.pack("<hh", *[int(8000 * math.sin(i / 16))] * 2) for i in range(44100 * 60)))
out, player = QAudioOutput(), QMediaPlayer()
player.setAudioOutput(out)
player.playbackStateChanged.connect(lambda s: log.say(f"audio {s.name}"))
player.errorOccurred.connect(lambda e, s: log.say(f"audio-error {s}"))
player.setSource(QUrl.fromLocalFile("/tmp/tone.wav"))
player.play()
engine = QQmlApplicationEngine()
engine.rootContext().setContextProperty("log", log)
engine.loadData(QML)
sys.exit(app.exec() if engine.rootObjects() else 1)
