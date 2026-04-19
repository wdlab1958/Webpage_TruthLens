"""
DnCNN Network Architecture (Zhang et al., 2017)

Residual learning framework for image denoising.
Network output = noise estimate. Clean image = input - output.

This implementation matches the cszn/KAIR dncnn_color_blind.pth weights:
  - 20 Conv layers (no BatchNorm), indices 0,2,4,...,38
  - Layer 0: Conv(3→64) + ReLU
  - Layers 2-36: Conv(64→64) + ReLU (17 layers)
  - Layer 38: Conv(64→3) (output)

Reference: https://github.com/cszn/KAIR
License: Apache 2.0
"""

import torch
import torch.nn as nn


class DnCNN(nn.Module):
    """DnCNN color blind denoiser — matches dncnn_color_blind.pth weights."""

    def __init__(self, in_nc=3, out_nc=3, nc=64, nb=20):
        """
        Args:
            in_nc: Input channels (3 for color)
            out_nc: Output channels (3 for color)
            nc: Feature channels (64)
            nb: Total conv layers (20 for color_blind weights)
        """
        super().__init__()
        layers = []
        # Layer 0: Conv + ReLU
        layers.append(nn.Conv2d(in_nc, nc, 3, padding=1, bias=True))
        layers.append(nn.ReLU(inplace=True))
        # Middle layers: Conv + ReLU (nb-2 layers)
        for _ in range(nb - 2):
            layers.append(nn.Conv2d(nc, nc, 3, padding=1, bias=True))
            layers.append(nn.ReLU(inplace=True))
        # Last layer: Conv only
        layers.append(nn.Conv2d(nc, out_nc, 3, padding=1, bias=True))

        self.model = nn.Sequential(*layers)

    def forward(self, x):
        """Returns noise estimate (residual)."""
        return self.model(x)
