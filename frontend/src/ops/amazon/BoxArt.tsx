import { useId } from 'react'

/** Locally drawn illustration for the HomeNest demonstration only. */
export function BoxArt({view=0}:{view?:number}) {
  const id=useId().replace(/:/g,'')
  const fill=(s:string)=>'url(#'+id+s+')'
  return <svg role="img" aria-label={['Beige fabric storage box','Closet shelf','Dimensions','Woven fabric detail'][view]}
    viewBox={view===3?'108 145 167 134':'0 0 520 420'} width="100%" xmlns="http://www.w3.org/2000/svg">
    <defs>
      {[
        ['front','#e5d8c2','#c4b194'],['side','#ac967b','#89745d'],['top','#fff9ec','#deceb7'],
        ['linen','#fffaf0','#bfb3a6'],['wood','#d9b891','#b79672'],
      ].map(([name,a,b])=><linearGradient id={id+name} key={name} x2=".35" y2="1">
        <stop stopColor={a}/><stop offset="1" stopColor={b}/></linearGradient>)}
      <pattern id={id+'weave'} width="3" height="3" patternUnits="userSpaceOnUse">
        <path stroke="#73563a" opacity=".19" strokeWidth=".55" d="M0 1h3M1 0v3"/>
        <path stroke="#fff" opacity=".34" strokeWidth=".6" d="M0 2h3M2 0v3"/>
      </pattern>
      <filter id={id+'blur'} x="-40%" y="-80%" width="180%" height="260%"><feGaussianBlur stdDeviation="9"/></filter>
      <g id={id+'box'} strokeLinejoin="round">
        <path d="M55 292L194 360 476 304 339 239Z" fill="#44321e" opacity=".27" filter={fill('blur')}/>
        <path d="M59 124L331 143 331 347 59 302Z" fill={fill('front')}/>
        <path d="M331 143L463 103V284L331 347Z" fill={fill('side')}/>
        <path d="M59 124L331 143 463 103V284L331 347 59 302Z" fill={fill('weave')} />
        <path d="M59 126V302L331 347V144M331 347L463 284V104" fill="none" stroke="#8d775b" strokeWidth="4"/>
        <path d="M63 140V298L327 341V151M336 341L459 281V116" fill="none" stroke="#fff3d7" strokeWidth="1.4" strokeDasharray="3 2"/>
        <path d="M58 138L331 165 464 121" fill="none" stroke="#4b311f" strokeWidth="13" opacity=".21"/>
        <path d="M51 106L201 67 469 81 334 131Z" fill={fill('top')}/>
        <path d="M51 106L334 131V163L51 136Z" fill={fill('front')}/>
        <path d="M334 131L469 81V117L334 163Z" fill={fill('side')}/>
        <path d="M51 106L201 67 469 81V117L334 163 51 136Z" fill={fill('weave')} stroke="#b19b80" strokeWidth="2"/>
        <path d="M52 108L334 133 468 83" stroke="#fff7e8" strokeWidth="3" fill="none"/>
        <path d="M53 132L334 159 468 113" fill="none" stroke="#7e674f" strokeWidth="1.2" strokeDasharray="4 2"/>
        <g transform="matrix(1 .115 0 1 134 183)">
          <path d="M0 1Q54 22 111 1V21Q55 47 0 21Z" fill="#423023" opacity=".3"/>
          <path d="M0 0Q54 12 111 0V19Q55 34 0 19Z" fill="#755139" stroke="#543823"/>
          <path d="M2 4Q55 15 109 4M2 15Q55 30 109 15" fill="none" stroke="#eaccaa" strokeDasharray="2 2"/>
          {[0,98].map(x=><g key={x}><rect x={x} y="-4" width="14" height="28" rx="2" fill="#916346"/><circle cx={x+7} cy="9" r="3" fill="#cda87b"/></g>)}
          <rect x="18" y="70" width="77" height="25" fill="#faf3e5" stroke="#a18a6f"/>
          <text x="57" y="87" fontFamily="Georgia" textAnchor="middle" fontSize="14" fill="#544330">HomeNest</text>
        </g>
      </g>
    </defs>
    <rect width="520" height="420" fill={view===1?'#dfd2c0':'#faf9f6'}/>
    {view===1?<g>
      <rect width="520" height="24" fill={fill('wood')}/>
      {[0,195].map(y=><g key={y} transform={'translate(0 '+y+')'}>
        <rect y="193" width="520" height="18" fill={fill('wood')}/>
        <use href={'#'+id+'box'} transform={y?'translate(216 -23) scale(.62)':'translate(-9 -23) scale(.62)'}/>
        {[0,1,2,3].map(i=><rect key={i} x={(y?36:309)+i*2} y={157-32*i} width="173" height="34" rx="14" fill={i===1?'#788e84':fill('linen')}/>)}
      </g>)}
    </g>:<use href={'#'+id+'box'}/>}
    {view===2&&<g fontFamily="Arial" fontSize="18" fill="#244a42">
      <path d="M58 323L331 370 465 304M30 108V302M24 108H36M24 302H36" stroke="#244a42" strokeWidth="1.5" fill="none"/>
      <text x="148" y="380">50 cm</text><text x="390" y="366">40 cm</text><text transform="translate(22 230) rotate(-90)">30 cm</text>
    </g>}
  </svg>
}

