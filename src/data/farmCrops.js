// Supported farm crop records. Market keywords deliberately distinguish unprocessed crops from processed products.
const crop=(label,telugu,hindi,group,symbol,aliases,checks)=>({label,telugu,hindi,group,symbol,aliases,checks});
export const CROPS={
 paddy:crop('Paddy (rice)','వరి','धान','Grains','🌾',['paddy','dhan'],['Inspect bunds and drainage outlets.','Check field water depth and crop stage before irrigating.']),
 maize:crop('Maize','మొక్కజొన్న','मक्का','Grains','🌽',['maize','corn'],['Inspect plants for lodging and standing water.','Check root-zone moisture and damaged cobs.']),
 wheat:crop('Wheat','గోధుమ','गेहूँ','Grains','🌾',['wheat'],['Inspect crop stand and soil moisture.','Check grain maturity and storage readiness before harvest.']),
 jowar:crop('Jowar (sorghum)','జొన్న','ज्वार','Grains','🌾',['jowar','sorghum'],['Inspect stalks and ear heads for damage.','Check crop maturity and dry storage space.']),
 bajra:crop('Bajra (pearl millet)','సజ్జ','बाजरा','Grains','🌾',['bajra','pearl millet'],['Inspect crop stand and ear heads.','Check grain maturity before scheduling harvest.']),
 ragi:crop('Ragi (finger millet)','రాగి','रागी','Grains','🌾',['ragi','finger millet'],['Inspect plants for lodging and damaged heads.','Check maturity and drying arrangements.']),
 millets:crop('Other millets','చిరుధాన్యాలు','अन्य मोटे अनाज','Grains','🌾',['foxtail millet','little millet','barnyard millet','kodo millet','proso millet','millet'],['Identify the millet variety and growth stage.','Check grain heads and soil moisture.']),
 cotton:crop('Cotton','పత్తి','कपास','Cash crops','✿',['cotton'],['Check low areas for waterlogging.','Inspect boll condition and field access before harvesting.']),
 sugarcane:crop('Sugarcane','చెరకు','गन्ना','Cash crops','🎋',['sugarcane','sugar cane'],['Inspect stalks for lodging and damaged leaves.','Check drainage and coordinate harvest with your buyer.']),
 groundnut:crop('Groundnut','వేరుశెనగ','मूंगफली','Oilseeds','🥜',['groundnut','ground nut','peanut'],['Inspect soil around roots and pods.','Check pod maturity and drying conditions before lifting.']),
 soybean:crop('Soybean','సోయాబీన్','सोयाबीन','Oilseeds','🫘',['soyabean','soybean','soya bean'],['Check field drainage and pod condition.','Inspect seed maturity before harvest.']),
 sesame:crop('Sesame','నువ్వులు','तिल','Oilseeds','🌱',['sesamum','sesame'],['Inspect plants for standing water and damaged capsules.','Check capsule maturity before cutting.']),
 sunflower:crop('Sunflower','పొద్దుతిరుగుడు','सूरजमुखी','Oilseeds','🌻',['sunflower'],['Inspect flower heads and stalk support.','Check maturity and seed drying arrangements.']),
 mustard:crop('Mustard','ఆవాలు','सरसों','Oilseeds','🌱',['mustard','rapeseed'],['Check flowering or pod development.','Inspect soil moisture and mature pods.']),
 castor:crop('Castor','ఆముదం','अरंडी','Oilseeds','🌱',['castor seed','castor'],['Inspect damaged capsules and waterlogging.','Keep harvested seed separate from food crops.']),
 redgram:crop('Red gram (tur)','కంది','अरहर','Pulses','🫘',['red gram','arhar','tur'],['Check flowering and pod condition.','Inspect low-lying areas for standing water.']),
 bengalgram:crop('Chickpea (bengal gram)','శనగ','चना','Pulses','🫘',['bengal gram','chickpea','gram'],['Inspect plants and pods for damage.','Check soil moisture and maturity before harvest.']),
 blackgram:crop('Black gram (urad)','మినుము','उड़द','Pulses','🫘',['black gram','urd bean','urad'],['Inspect pods and check drainage.','Plan drying and sorting after harvest.']),
 greengram:crop('Green gram (moong)','పెసర','मूंग','Pulses','🫘',['green gram','moong','mung'],['Check pod maturity across the field.','Inspect drainage and grain drying space.']),
 cowpea:crop('Cowpea','అలసంద','लोबिया','Pulses','🫘',['cowpea','lobia'],['Inspect vines and pod development.','Check drainage and harvest readiness.']),
 chilli:crop('Chilli','మిరప','मिर्च','Spices','🌶️',['green chilli','dry chillies','chilli','chillies','chili red','red chilli'],['Inspect drainage around beds and roots.','Check leaves and fruit for symptoms; seek local advice before treatment.']),
 turmeric:crop('Turmeric','పసుపు','हल्दी','Spices','🌱',['turmeric'],['Check soil around rhizomes for standing water.','Inspect leaves and plan clean handling after harvest.']),
 ginger:crop('Ginger','అల్లం','अदरक','Spices','🌱',['ginger'],['Inspect drainage around beds.','Check rhizome condition and harvest readiness.']),
 coriander:crop('Coriander','ధనియాలు','धनिया','Spices','🌿',['coriander','corriander'],['Inspect leaf or seed crop stage.','Check moisture and intended market grade.']),
 tomato:crop('Tomato','టమాటా','टमाटर','Vegetables','🍅',['tomato'],['Inspect fruit damage and plant supports.','Sort fruit by maturity and grade.']),
 onion:crop('Onion','ఉల్లిపాయ','प्याज','Vegetables','🧅',['onion'],['Check beds for standing water.','Inspect bulb condition and drying space.']),
 potato:crop('Potato','బంగాళాదుంప','आलू','Vegetables','🥔',['potato'],['Inspect ridges for erosion and exposed tubers.','Check tuber condition and shaded storage.']),
 brinjal:crop('Brinjal (eggplant)','వంకాయ','बैंगन','Vegetables','🍆',['brinjal','eggplant'],['Inspect fruit and stems for damage.','Check harvest grade and clean crates.']),
 okra:crop('Okra (bhindi)','బెండకాయ','भिंडी','Vegetables','🌱',['bhindi','ladies finger','okra'],['Inspect tender pods and plant condition.','Check market grade before picking.']),
 cabbage:crop('Cabbage','క్యాబేజీ','पत्तागोभी','Vegetables','🥬',['cabbage'],['Inspect heads for damage and standing water.','Check maturity and clean crates.']),
 cauliflower:crop('Cauliflower','కాలీఫ్లవర్','फूलगोभी','Vegetables','🥦',['cauliflower'],['Inspect curds for quality and damage.','Check maturity and transport arrangements.']),
 gourds:crop('Gourds & cucumber','తీగ కూరలు','लौकी व खीरा','Vegetables','🥒',['gourd','ridgeguard','snakeguard','cucumbar','cucumber','tinda','pumpkin'],['Inspect vines, fruit and trellis support.','Check harvest grade and packaging.']),
 leafy:crop('Leafy vegetables','ఆకుకూరలు','पत्तेदार सब्जियाँ','Vegetables','🥬',['leafy vegetable','spinach','amaranth','methi'],['Inspect leaves and bed drainage.','Check clean water, shade and timely transport.']),
 banana:crop('Banana','అరటి','केला','Fruit & trees','🍌',['banana'],['Inspect bunches and plant support.','Check maturity and handling arrangements.']),
 mango:crop('Mango','మామిడి','आम','Fruit & trees','🥭',['mango'],['Inspect flower or fruit stage and fallen fruit.','Check picking maturity and packing.']),
 citrus:crop('Citrus (lemon & sweet lime)','నిమ్మ / బత్తాయి','नींबू / मौसंबी','Fruit & trees','🍋',['lemon','lime','mousambi','orange','citrus'],['Inspect fruit condition and tree health.','Check grade and clean packing material.']),
 coconut:crop('Coconut','కొబ్బరి','नारियल','Fruit & trees','🥥',['coconut'],['Inspect trees from a safe position.','Confirm harvest maturity with an experienced worker.']),
 watermelon:crop('Watermelon','పుచ్చకాయ','तरबूज','Fruit & trees','🍉',['water melon','watermelon'],['Inspect vines and fruit damage.','Check maturity and careful loading arrangements.']),
 other:crop('Other crop','ఇతర పంట','अन्य फसल','Other','🌱',[],['Identify your crop, variety and growth stage.','Check soil, plant condition and market requirements with a local expert.'])
};
export const STAGES={unknown:'Not recorded',seedling:'Seedling',vegetative:'Growing',flowering:'Flowering / fruiting',harvest:'Harvest stage'};
export const STAGE_CHECKS={unknown:'Identify the growth stage before planning field work.',seedling:'Check establishment, gaps and soil moisture.',vegetative:'Walk the field to check growth, weeds and damaged plants.',flowering:'Inspect flowers, developing fruit or pods and stress symptoms.',harvest:'Check maturity, local forecast, labour, storage and transport.'};
export function cropName(key,language='en'){const c=CROPS[key]||CROPS.other;return language==='te'?c.telugu:language==='hi'?c.hindi:c.label;}
export function cropMatches(cropKey,commodity){
 const c=CROPS[cropKey];if(!c||cropKey==='other')return false;
 const n=String(commodity||'').toLowerCase().replace(/[^a-z0-9]+/g,' ').trim();
 // Processed products and seeds are not interchangeable with a grower's crop.
 if(/\b(dal|oil|cake|flour|jaggery)\b/.test(n)||(/\bseed\b/.test(n)&&!['castor','coriander','mustard','sesame','sunflower'].includes(cropKey)))return false;
 return c.aliases.some(a=>new RegExp('(?:^| )'+a.replace(/[.*+?^${}()|[\]\\]/g,'\\$&')+'(?: |$)').test(n))&&!(cropKey==='bengalgram'&&/\b(red|black|green|horse) gram\b/.test(n));
}
export function cropFilter(query,group='All'){
 const q=query.trim().toLowerCase();return Object.entries(CROPS).filter(([,c])=>(group==='All'||c.group===group)&&[c.label,c.telugu,c.hindi,c.group].join(' ').toLowerCase().includes(q));
}
