"""Hilfsmodul ``hh_blender``, das blender_run neben das Skript des Agenten legt (``import hh_blender``)."""
from __future__ import annotations

PRELUDE = '''\
"""HydraHive-Hilfen für Blender-Skripte (headless)."""
import bpy


def use_gpu(scene=None):
    """Cycles auf die NVIDIA-GPU stellen (OptiX, sonst CUDA). Ohne GPU bleibt es bei der CPU.

    Gibt "OPTIX", "CUDA" oder "CPU" zurück."""
    scene = scene or bpy.context.scene
    scene.render.engine = "CYCLES"
    prefs = bpy.context.preferences.addons["cycles"].preferences
    for kind in ("OPTIX", "CUDA"):
        try:
            prefs.compute_device_type = kind
            prefs.refresh_devices()
        except Exception:
            continue
        gpus = [d for d in prefs.devices if d.type == kind]
        if gpus:
            for d in prefs.devices:
                d.use = d.type == kind
            scene.cycles.device = "GPU"
            return kind
    scene.cycles.device = "CPU"
    return "CPU"
'''
