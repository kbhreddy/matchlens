"""Window management and timestamp-driven playback."""

import pygame as pg

from tracking.playback import Playback
from .controls import Controls, Layout
from .renderer import Renderer, font


def run(sequence, index):
    try:
        pg.display.init()
        pg.font.init()
        pg.display.set_caption("MatchLens  /  Tactical Studio")
        width, height = pg.display.get_desktop_sizes()[0]
        screen = pg.display.set_mode((min(1200, int(width * .9)), min(860, int(height * .85))),
                                     pg.RESIZABLE)
        renderer = Renderer(sequence)
        playback = Playback(sequence, index)
        controls = Controls(playback, sequence.pitch)
        dirty = True
        while True:
            moving = playback.playing
            playback.update()
            if dirty or moving:
                renderer.draw(screen, playback.frame, controls.labels, playback, controls)
                pg.display.flip()
                dirty = False
            event = pg.event.wait(16) if playback.playing else pg.event.wait()
            for action in [event, *pg.event.get()]:
                if action.type in (pg.QUIT, pg.WINDOWCLOSE):
                    return
                if action.type in (pg.WINDOWEXPOSED, pg.WINDOWSIZECHANGED,
                                   pg.WINDOWRESIZED, pg.WINDOWRESTORED):
                    dirty = True
                if action.type == pg.KEYDOWN and action.key == pg.K_ESCAPE and not controls.help_open:
                    return
                if controls.handle(action, Layout(screen.get_size())):
                    dirty = True
    finally:
        font.cache_clear()
        pg.quit()
