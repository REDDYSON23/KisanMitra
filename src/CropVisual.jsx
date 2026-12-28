import React from 'react';
export const CROPS={paddy:{label:'Paddy',telugu:'వరి',color:'#d5b454',symbol:'🌾'},cotton:{label:'Cotton',telugu:'పత్తి',color:'#edece3',symbol:'✿'},maize:{label:'Maize',telugu:'మొక్కజొన్న',color:'#e6b74c',symbol:'🌽'},chilli:{label:'Chilli',telugu:'మిరప',color:'#e35a43',symbol:'🌶️'}};
export default function CropVisual({crop='paddy',small=false}){
 const type=CROPS[crop]?crop:'paddy';
 return <div className={'crop-illustration crop-'+type+(small?' crop-mini':'')} aria-hidden="true"><div className="crop-ground"/><div className="crop-shine"/>{[0,1,2].map(i=><div key={i} className={'crop-stalk stalk-'+i}><i className="crop-stem"/><i className="crop-leaf leaf-l"/><i className="crop-leaf leaf-r"/><i className="crop-leaf leaf-top"/><i className="crop-fruit"><em/><em/><em/><em/><em/></i></div>)}<div className="crop-dots"><i/><i/><i/></div></div>
}
