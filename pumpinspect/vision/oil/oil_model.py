"""Automatic local oil-like stain instance segmentation. No manual prompts."""
from pathlib import Path
from ...paths import MODELS, VAR
import os,json,time
ROOT=Path(__file__).resolve().parent
for key,value in {'YOLO_CONFIG_DIR':str(VAR/'ultralytics'),'YOLO_OFFLINE':'true','YOLO_AUTOINSTALL':'false','MPLCONFIGDIR':str(VAR/'matplotlib')}.items():os.environ[key]=value
import numpy as np,torch,cv2
from safetensors.torch import load_file
from ultralytics import YOLO
from ultralytics.utils import SETTINGS
SETTINGS.update({'sync':False})
torch.set_num_threads(4)
DEFAULT_THRESHOLD=.8
class OilDetector:
 def __init__(self,variant='nano'):
  if variant not in ['nano','medium']:raise ValueError('Unknown model')
  self.variant=variant;self.name='spill_leak_nano' if variant=='nano' else 'spill_leak'
  meta=json.loads((ROOT/'models'/f'{self.name}.json').read_text(encoding='utf-8'))
  path=ROOT/'models'/meta['architecture']['yaml_file']
  self.yolo=YOLO(str(path),task='segment',verbose=False)
  self.yolo.model.load_state_dict(load_file(str(MODELS/'oil'/f'{self.name}.safetensors')),strict=True)
  self.yolo.model.names={int(k):v for k,v in meta['names'].items()}
 def predict(self,rgb,imgsz=960):
  t=time.perf_counter()
  result=self.yolo.predict(source=cv2.cvtColor(rgb,cv2.COLOR_RGB2BGR),conf=.05,imgsz=imgsz,device=os.environ.get('PUMP_DEVICE','cpu'),verbose=False,retina_masks=True,save=False,max_det=40)[0]
  masks=[];detections=[]
  if result.masks is not None:
   for index,(box,mask) in enumerate(zip(result.boxes,result.masks.data.cpu().numpy())):
    masks.append(mask>.5);detections.append({'id':index,'class':self.yolo.names[int(box.cls[0])],'confidence':float(box.conf[0]),'bbox_xyxy':[float(v) for v in box.xyxy[0]]})
  return {'instances':masks,'detections':detections,'seconds':round(time.perf_counter()-t,4),'model':self.variant,'imgsz':imgsz}
