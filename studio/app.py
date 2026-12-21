"""Window management and static view controls."""

import pygame as pg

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
        labels = True
        dirty = True
        while True:
            if dirty:
                renderer.draw(screen, sequence.frames[index], labels)
                pg.display.flip()
                dirty = False
            event = pg.event.wait()
            for action in [event, *pg.event.get()]:
                if action.type in (pg.QUIT, pg.WINDOWCLOSE):
                    return
                if action.type in (pg.WINDOWEXPOSED, pg.WINDOWSIZECHANGED,
                                   pg.WINDOWRESIZED, pg.WINDOWRESTORED):
                    dirty = True
                if action.type == pg.KEYDOWN:
                    if action.key == pg.K_ESCAPE:
                        return
                    if action.key == pg.K_l:
                        labels = not labels
                        dirty = True
    finally:
        font.cache_clear()
        pg.quit()
