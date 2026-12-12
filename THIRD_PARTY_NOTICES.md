# 第三方组件 / Third-party components

[简体中文](#简体中文) · [English](#english)

## 简体中文

Windows x64 便携包在本机运行，使用下列第三方组件。便携包的 `licenses` 目录和 `NOTICE-pypinyin.txt` 保留相关许可文本。下列链接指向各组件的源码或发行资料。

Qt、PySide6 和 Shiboken6 以动态库形式随程序一起提供，适用 GNU LGPL 第 3 版。若要使用自行编译的兼容库，可下载对应标签的应用源码，按 README 创建虚拟环境，安装替换版的 PySide6 与 Shiboken6，运行 `python main.py` 或用 `python build.py` 重新打包。允许为调试对这些库的修改而进行逆向工程。

地图、游戏图标及模组资源由程序从本机读取。它们归各自的权利人所有，发行包未附带这些资源。

## English

The Windows x64 archive includes component notices in `licenses` and `NOTICE-pypinyin.txt`. The links below point to upstream source or release information.

The program bundles Qt, PySide6 and Shiboken6 as dynamic libraries under the GNU LGPL version 3. To use compatible replacements, check out the source at the release tag, follow the README to create a virtual environment, install your replacement PySide6 and Shiboken6 builds, then run `python main.py` or rebuild with `python build.py`. Reverse engineering for debugging modifications to these libraries is permitted.

The program reads maps, game icons and mod resources from local installations. Those assets belong to their respective owners and are excluded from the distribution.

## 组件与源码 / Components and sources

| 组件 / Component | 版本 / Version | 源码与声明 / Sources and notices |
| --- | --- | --- |
| Python | 3.13.3 | [CPython](https://github.com/python/cpython/tree/v3.13.3) · [PSF and bundled components](https://github.com/python/cpython/blob/v3.13.3/LICENSE) |
| Qt | 6.11.3 | [Base](https://github.com/qt/qtbase/tree/v6.11.3) · [SVG](https://github.com/qt/qtsvg/tree/v6.11.3) · [Image formats](https://github.com/qt/qtimageformats/tree/v6.11.3) · [Translations](https://github.com/qt/qttranslations/tree/v6.11.3) |
| PySide6 Essentials, Shiboken6 | 6.11.3 | [Qt for Python](https://github.com/qtproject/pyside-pyside-setup/tree/v6.11.3) · [LGPL v3](https://github.com/qt/qtbase/blob/v6.11.3/LICENSES/LGPL-3.0-only.txt) · [GPL v3](https://github.com/qt/qtbase/blob/v6.11.3/LICENSES/GPL-3.0-only.txt) |
| pypinyin | 0.55.0 | [pypinyin](https://github.com/mozillazg/python-pinyin) · [MIT](NOTICE-pypinyin.txt) · [pinyin-data](https://github.com/mozillazg/pinyin-data) · [phrase-pinyin-data](https://github.com/mozillazg/phrase-pinyin-data) |
| PyInstaller | 6.22.3 | [Bootloader and packaging tools](https://github.com/pyinstaller/pyinstaller) · `licenses/PyInstaller-6.22.3.txt` in the portable archive |
