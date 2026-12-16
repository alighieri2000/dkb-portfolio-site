---
title: Life-Sized Drone Puppet
subtitle: My drone kit rebuilt at 1:1 scale, with spinning rotors and lights, puppeteered from a selfie stick
year: 2026
client: Personal build, for Katsucon 2026
role: Design, fabrication, and wiring
materials: Lightweight PLA and PETG, dowels, adhesive vinyl, servos, addressable LEDs
tools: Maya, FDM printing, soldering, Arduino, airbrush
summary: My articulated drone kit scaled up to life size and made to be carried: lightweight filament, parts that print flat, dowels where the kit used friction fits, and wiring for rotors that spin. Based on the drone enemy from ARC Raiders.
cover: lifesized.png
focus: 33% 0%
framing: {"lifesized.png": [35.8, 23.6, 1.15]}
cover_mode: slideshow
slides: ["lifesized.png", "Puppet.png", "WaspBed.png"]
slide_hold: 0.7
slide_fade: 0.2
size: half
order: 5
draft: true
---

A life-sized drone on the end of a selfie stick, with rotors that spin and lights wired in.

![](lifesized.png)

It had to be 1:1, light, and something I could actually print and put together. The in-game mesh is complex and runs on video game logic: nothing in it has to be assembled.

## From game mesh to parts

I rebuilt the in-game mesh as clean quads, so the curves could be smoothed for full size and keep their edge loops.

![](Retopo.png)

Then I tore it apart into pieces that print flat on the bed.

![](FlatBed.png)

## Bigger than the kit

This is the large version of my [articulated drone kit](../arc-wasp/). At this size I used dowels where the kit relies on friction fits, added wire channels, and left more room inside for the electronics.

![](WaspBed.png)

## Rotors and lights

Four small servos spin the rotors. Addressable LEDs sit in the rotors and the eye. All of it runs on Arduino, and I soldered the wiring. The battery sits off the drone, and the long wire run made the lights flicker until I added a capacitor where the power splits.

## On the stick

The drone sits on a hinge I designed and printed, on top of a selfie stick. It is printed in lightweight PLA and left mostly bare, with filler, sanding, and spray paint only where it needed it.

![](Puppet.png)
