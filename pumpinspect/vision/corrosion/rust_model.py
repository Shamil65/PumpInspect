import os
from ...paths import MODELS, VAR
os.environ.setdefault('HF_HUB_OFFLINE','1')
os.environ.setdefault('TORCH_HOME', str(VAR / 'torch'))
import cv2,numpy as np,torch
import segmentation_models_pytorch as smp
from safetensors.torch import load_file
torch.set_num_threads(4)
class RustSegmenter:
    def __init__(self):
        sd=load_file(str(MODELS/'corrosion/ostrava_unetpp_resnet50.safetensors'))
        self.model=smp.UnetPlusPlus(encoder_name='resnet50',encoder_weights=None,classes=1)
        self.model.load_state_dict({k[6:]:v for k,v in sd.items() if k.startswith('model.')},strict=True)
        self.device=os.environ.get('PUMP_DEVICE','cpu');self.model.to(self.device).eval();self.mean=sd['mean'].to(self.device);self.std=sd['std'].to(self.device)
    @torch.inference_mode()
    def raw(self,rgb,size=256,flip=False):
        a=cv2.resize(rgb,(size,size),interpolation=cv2.INTER_NEAREST)
        x=torch.from_numpy(a.transpose(2,0,1).copy()).float()[None]
        # Deliberately retain 0..255: this checkpoint was TRAINED with ToTensorV2
        # on uint8 arrays and (image - ImageNet mean) / ImageNet std, without /255.
        x=(x.to(self.device)-self.mean)/self.std
        if flip:x=torch.flip(x,[-1])
        p=self.model(x).sigmoid()
        if flip:p=torch.flip(p,[-1])
        return p[0,0].cpu().numpy()
    def predict(self,rgb,mode='quality'):
        mode = 'multiscale' if mode == 'quality' else mode
        sizes=[256,384] if mode=='multiscale' else [384] if mode=='detail384' else [512] if mode=='detail512' else [256]
        maps=[]
        for size in sizes:
            for flip in ([False,True] if mode in ('tta256','multiscale') else [False]):
                p=self.raw(rgb,size,flip)
                maps.append(cv2.resize(p,(rgb.shape[1],rgb.shape[0]),interpolation=cv2.INTER_LINEAR))
        return np.mean(maps,axis=0).astype(np.float32)
