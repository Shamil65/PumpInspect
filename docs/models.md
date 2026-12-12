# Модели и материалы

Веб-демо и ручной осмотр запускаются без весов. Для распознавания используйте файлы из полного клона Hack‑102 с загруженными объектами Git LFS. Текущие пути можно заполнить копированием из прежнего клона по таблице ниже.

| Назначение | Путь в Hack‑102 | Путь в `local-assets/models/` |
| :--- | :--- | :--- |
| UNet++ · коррозия | `детекция ржавчины/models/ostrava_unetpp_resnet50.safetensors` | `corrosion/ostrava_unetpp_resnet50.safetensors` |
| CLIPSeg · следы масла | Весь `детекция масла/models/clipseg/` | `oil/clipseg/` |
| YOLO Nano · следы масла | `детекция масла/models/spill_leak_nano.safetensors` | `oil/spill_leak_nano.safetensors` |
| YOLOv8n · трещины | `детекция поломок/models/specialists/crack_yolov8n.pt` | `crack/crack_yolov8n.pt` |
| OpenVINO · манометр | `Насос — 3D и мобильный осмотр/gauge/ov/meter_det_model/{model.pdmodel,model.pdiparams}` | `gauge/meter_det_model/` |
| OpenVINO · сегментация шкалы | `Насос — 3D и мобильный осмотр/gauge/ov/meter_seg_model/{model.pdmodel,model.pdiparams}` | `gauge/meter_seg_model/` |

Статические демонстрационные материалы и веса имеют собственные условия использования. Локальный каталог с весами и PDF исключён из Git. Укажите `PUMP_ASSETS`, если он расположен в другом месте.

Для режима осмотра корпуса скопируйте `references.npz`, `normal.png`, `broken.png` и `scene.png` из каталога `body/` прежнего стенда в `local-assets/body/`.

## Источники

- **Three.js r180** используется с локальными модулями и исходной лицензией MIT. [Лицензия](../web/vendor/three/LICENSE.txt)
- **Water pump** — базовая 3D-модель Grab3D, CC0. В сцену добавлены трубопровод, QR, манометр и учебные зоны дефектов. [Исходная модель](https://grab3d.com/models/tools/water-pump/)
- **Ostrava** — набор данных Matěj Frič для модели коррозии. [Набор данных](https://doi.org/10.5281/zenodo.11235637) · [Сегментация коррозии](https://github.com/matejfric/corrosion-segmentation)
- **CLIPSeg** и **Spill Leak Detection Nano** используются совместно при поиске пятен. [CLIPSeg](https://huggingface.co/CIDAS/clipseg-rd64-refined) · [YOLO Nano](https://huggingface.co/kareem1232/spill_leak_detection_nano)
- **YOLOv8 Crack Segmentation** предоставляет веса для трещин. [Карточка OpenSistemas](https://huggingface.co/OpenSistemas/YOLOv8-crack-seg)
- **Meter Reader** используется для демошкалы манометра 0–1,6 кПа. [Пример OpenVINO](https://github.com/openvinotoolkit/openvino_notebooks/tree/latest/notebooks/meter-reader)
