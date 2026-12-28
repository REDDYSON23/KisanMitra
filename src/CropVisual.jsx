import React from 'react';
import {CROPS} from './data/farmCrops';
export {CROPS} from './data/farmCrops';
export default function CropVisual({crop='paddy',small=false,stage='unknown'}){
 const type=CROPS[crop]?crop:'other',c=CROPS[type];
 const classic=['paddy','cotton','maize','chilli'].includes(type);
 return <div className={'crop-illustration crop-'+type+(small?' crop-mini':'')+' fa-stage-'+stage} aria-hidden="true"><div className="crop-ground"/><div className="crop-shine"/>{[0,1,2].map(i=><div key={i} className={'crop-stalk stalk-'+i}><i className="crop-stem"/><i className="crop-leaf leaf-l"/><i className="crop-leaf leaf-r"/><i className="crop-leaf leaf-top"/>{classic?<i className="crop-fruit"><em/><em/><em/><em/><em/></i>:<span className="fa-crop-symbol">{c.symbol}</span>}</div>)}<div className="crop-dots"><i/><i/><i/></div></div>
}
