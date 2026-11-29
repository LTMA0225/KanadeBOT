"""Whosin (音游窝) domain services.

This package is an independent reimplementation of the parts of the
``astrbot_plugin_dcs_whosin`` plugin that the desktop core needs.  It does not
import AstrBot or NapCat runtime modules.
"""

from .service import WhosinService, mask_config

__all__ = ["WhosinService", "mask_config"]
