# 环境与依赖

采用 Python 3.9 以上，建议 3.11。使用系统 Python 或隔离环境。以下为本地确认能导入的组合，不向正式环境自动安装。具备安装权限且需复建时可在独立 3.11 虚拟环境运行

```bash
python -m pip install lxml==4.9.3 matplotlib==3.10.6 numpy==2.3.3 Pillow==11.3.0 openpyxl==3.0.10 PyMuPDF==1.27.1
```

其他 Python 版本选择本机兼容发行版。纯文本、JSON、CSV 与基本校验用标准库。XML 制作编辑与审计需要 lxml。程序为独立编写，未捆绑下列库、字体或外部工具。按各组件原许可使用，需外发环境时另核许可。入口先 probe，查看 interpreter、modules、commands、fonts 与实际错误。

|组件及来源|许可与用途|缺失时|
|---|---|---|
|[Python](https://www.python.org/) 3.11.7|PSF，命令运行|须准备解释器|
|[lxml](https://pypi.org/project/lxml/) 4.9.3|BSD，保留 XML 原树|无此库无法完成 SVG 分支|
|[Matplotlib](https://pypi.org/project/matplotlib/) 3.10.6、[NumPy](https://pypi.org/project/numpy/) 2.3.3|Matplotlib 许可、BSD，统计图、色图和像素计算|不能确认的制作或灰度项需披露|
|[Pillow](https://pypi.org/project/Pillow/) 11.3.0|HPND，栅格检查和 TIFF|无法检查或增导|
|[openpyxl](https://pypi.org/project/openpyxl/) 3.0.10、[xlrd](https://pypi.org/project/xlrd/) 可选|MIT、BSD，xlsx/xlsm 读缓存值、xls|缺表引擎时回有依据的等价表，不能编值|
|[PyMuPDF](https://pypi.org/project/PyMuPDF/) 1.27.1|AGPL 或商业许可，按授权选用。读 PDF、转图、查尺寸|可用下述后端，能力不同|
|[pdfplumber](https://pypi.org/project/pdfplumber/) 可选|MIT，提表及回退文字|看原页。可选库按需 pip install pdfplumber xlrd|
|[Poppler](https://poppler.freedesktop.org/)、[Tesseract](https://github.com/tesseract-ocr/tesseract)|GPL 系、Apache 2.0，文本、字体、页图、EPS、稀疏页 OCR|按页人工读图，语言包不足须注明|
|[librsvg](https://gitlab.gnome.org/GNOME/librsvg)、[Inkscape](https://inkscape.org/)、[CairoSVG](https://cairosvg.org/)|LGPL、GPL、LGPL，SVG 导出|按交付表回退|
|[Chromium](https://www.chromium.org/)、[LibreOffice](https://www.libreoffice.org/)、[Ghostscript](https://www.ghostscript.com/)|分别为 BSD 系及第三方许可、MPL 系、AGPL 或商业许可。可选 PDF 或 EPS|仅在实际可用和获准时执行|
|[Fontconfig](https://www.freedesktop.org/wiki/Software/fontconfig/)、[Noto CJK](https://github.com/notofonts/noto-cjk)|宽松许可、OFL，字体发现和中文排版|核对系统授权字体，未打包 Windows 字体|

系统工具通过获准的系统包管理器安装后置于 PATH，版本与路径按现场 probe 及各命令版本信息为准。未列固定版本者不要求安装，其他仅探测的工具不作为依赖。无网络运行，先检查 SVG 外部链接、脚本、外部字体、嵌入对象，只用许可的本地材料；可疑内容不得交浏览器或外部转换器执行。
