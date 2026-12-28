function townCover(mode) {
  function sky(top, horizon, x, y, radius) {
    return `<defs><linearGradient id="${mode}Dawn" x2="0" y2="1">
      <stop stop-color="${top}"/><stop offset=".52" stop-color="${horizon}"/>
    </linearGradient></defs>
    <rect width="364" height="112" fill="url(#${mode}Dawn)"/>
    <circle cx="${x}" cy="${y}" r="${radius}" fill="#fff1bc"/>
    <path d="M5 22q19-4 28-4 8-8 17-3 15-12 30 1l17 1-13 2ZM233 13l25-3q10-8 24-1l21 3Z" fill="#ffffec" opacity=".58"/>`;
  }
  function birds(x, y, s) {
    return `<path transform="translate(${x} ${y}) scale(${s})" stroke="#394a54" stroke-width="1.3" fill="none"
      d="M0 0q5-1 8 4 3-7 10-7m-32 10q5 0 7 3 2-4 6-5m25-10q4 0 6 3 1-4 6-5"/>`;
  }
  function house(x, y, s) {
    return `<g transform="translate(${x} ${y}) scale(${s})">
      <path fill="#fff2c2" d="M0 0v-12l10-8 9 8V0Z"/>
      <path fill="#cc975f" d="M19 0v-13h25V0Z"/>
      <path fill="#aa4731" d="M-4-10 9-22h25l14 12H20L9-19-1-10Z"/>
      <path fill="#e47c46" d="M9-22h25l12 10H22Z"/>
      <path fill="#253f43" d="M6 0v-9h6v9zm17-9h5v5h-5zm9 0h8v5h-8z"/>
    </g>`;
  }
  function palm(x, y, s) {
    return `<g transform="translate(${x} ${y}) scale(${s})">
      <path fill="#624e33" d="M0 0Q-2-29 12-55 2-26 5 0Z"/>
      <path fill="#114841" d="M12-52Q-4-63-18-48q13-5 17-3v2l10-2q-15 4-16 20l8-10 1 3 8-11q-5 10 5 19l-2-19q13 6 18 18 2-13-15-21l14 2-2-3 11 4q-5-11-23-6l7-7-3-1 10-6q-12-2-18 13-7-20-25-13Q0-67 3-61h-4Z"/>
      <path fill="#568853" d="M12-52Q-6-61-16-49q12-8 28-3m2 0q11-7 24 2-12-5-24-2m-4-1Q1-69-9-68q9 2 19 15"/>
    </g>`;
  }
  function crane(x, y, s) {
    return `<g transform="translate(${x} ${y}) scale(${s})">
      <path fill="#604536" d="M-17 0l11-38h12L18 0h-6L2-28h-5L-12 0Z"/>
      <path stroke="#f4a626" stroke-width="3" fill="none" d="M-15 0-5-37H4L15 0M-11-15H10M-5-33l13 17m-3-17-13 17"/>
      <path stroke="#724637" stroke-width="1.4" fill="none" d="M-28-39 1-68 57-37M46-37v22m3 0v-22M-23-36h79"/>
      <path fill="#e0861f" d="M-5-36 0-70H3l6 34H5l-3-25-3 25Z"/>
      <path fill="#ffc346" d="M-30-42h87v5h-87Z"/>
      <path stroke="#884928" stroke-width="1" fill="none" d="M-30-41l4 4 4-4 4 4 4-4 4 4 4-4 4 4 4-4 4 4 4-4 4 4 4-4 4 4 4-4 4 4 4-4 4 4 4-4 4 4 4-4 4 4 4-4"/>
      <path fill="#344350" d="M-29-37h12v8h-12Zm24 0H9v7H-5Zm49 21h7v3h-7Z"/>
      <path fill="#fff2a1" d="M0-36h7v4H0Z"/>
    </g>`;
  }
  function quay() {
    return `${sky("#ec9360", "#ffde8a", 286, 37, 26)}
    <path fill="#d87955" opacity=".52" d="M0 29 69 37 94 32 148 53 187 49 222 61 270 66 302 59 364 36V89H0Z"/>
    <path fill="#756074" d="M0 43 20 41 46 49 90 55 125 64 175 70H0ZM252 74l50-9 13-6 10 2 24-12 15 3v23Z"/>
    <path fill="#4a878e" d="M0 71H364V112H0Z"/>
    <path fill="#24566b" d="M0 81h207l-38 5 89 6-111 2 43 5-190-1Zm0 22 230-2 134 5v6H0Z"/>
    <path fill="#ffda88" d="M253 71h73l-58 3zm19 5h39l-25 2zm-15 5h42l-16 2zm21 4h26l-15 2zm-12 5h60l-38 3zm8 7h30l-20 1z"/>
    ${birds(234, 17, 0.83)}${crane(143, 74, 0.73)}${crane(69, 78, 1)}
    <path fill="#273d4c" d="M0 72h116v8H0ZM0 42l27-7 27 9v29H0Z"/>
    <path fill="#ffc661" d="M0 42l27-9 30 10H0zm0 6h43v3H0Z"/>
    <path fill="#ba4e32" d="M6 58h33v14H6zm41 0h26v14H47z"/>
    <path fill="#2c777c" d="M19 54h25v18H19zm55 5h23v13H74Z"/>
    <path stroke="#263949" stroke-width="11" stroke-dasharray="1 3" opacity=".55" d="M6 65h92"/>
    <path fill="#263345" d="M89 69h111l30-6-13 22H101Z"/>
    <path fill="#dc5533" d="M98 81q77 4 124-3l-5 7H101Z"/>
    <path fill="#ffe5ab" d="M95 69V52h12v-8h24v10h6v15Z"/>
    <path fill="#25394b" d="M100 58h35v3h-35zm5-13h27v5h-27zm-8 8V38h6v15z"/>
    <path stroke="#263447" d="M118 45V31m-6 5h13m90 32V50"/>
    <path fill="#cc5531" d="M138 57h22v12h-22zm47 0h23v12h-23z"/>
    <path fill="#e8a049" d="M161 57h23v12h-23zm-18-10h22v9h-22Z"/>
    <path fill="#335b68" d="M166 47h22v9h-22Z"/>
    <path stroke="#49293b" opacity=".35" stroke-width="9" stroke-dasharray="1 3" d="M139 63h69m-65-12h43"/>
    <path stroke="#ffe0a6" d="M90 69h109l30-6M3 73h76"/>
    <path fill="#fff1c1" d="M58 84h70l27 2 74-3-15 4H88ZM293 83h40l-28 1Z"/>
    <path fill="#122f40" d="M0 95h56l67 17H0ZM295 78h36l-6 5h-23Z"/>
    <path fill="none" stroke="#483e45" stroke-width="1" d="M311 73V63m-4 5h8"/><path fill="#ce5536" d="M311 63h7l-7 3Z"/>
    <path fill="#fff0b6" d="M303 78v-5h13l6 5Z"/>
    <path fill="#162f3a" d="M14 98V86h-4v-4h18v4h-4v13Zm44 4V92h-3v-4h15v4h-3v11Z"/>
    <path fill="none" stroke="#71a4a2" stroke-width="1.5" d="M49 88h34m246-7h25m-203 9h43m-2 15h39m-165-8h14M78 93h52m7 4h26m20-5h41m-90 13h78m11-7h38m65-8h47m-70 13h44"/>`;
  }

  function awning(x, y, s, color) {
    return `<g transform="translate(${x} ${y}) scale(${s})">
      <path fill="#724539" d="M-19 0v-22h2V0Zm36 0v-22h2V0Zm-32-3v-8h32v8Z"/>
      <path fill="#f3a342" d="M-16-9q1-8 9-4 5-6 10 2 7-6 13 2Z"/>
      <path stroke="#dc4f2c" stroke-width="3" stroke-linecap="round" stroke-dasharray=".1 4" d="M-14-10H1"/>
      <path fill="#578448" d="M-1-8q5-10 15-3l1 3Z"/>
      <path fill="${color}" d="M-23-20l9-10h28l9 10v3h-46Z"/>
      <path fill="#ffefbb" d="M-17-20l7-10h5l-5 10v3h-7Zm13 0 2-10h4l2 10v3h-8Zm14 0-5-10h5l7 10v3h-7Z"/>
      <path stroke="#633631" opacity=".35" stroke-width="3" d="M-23-18h46"/>
    </g>`;
  }
  function walker(x, y, s, color) {
    return `<g transform="translate(${x} ${y}) scale(${s})">
      <ellipse cx="3" rx="6" ry="1" fill="#9d6040" opacity=".6"/>
      <path stroke="#473136" stroke-width="1.7" d="M-2 0l2-7 3 7"/>
      <path fill="${color}" d="M-3-4l1-8q2-3 4 0l2 8Z"/>
      <circle cy="-14" r="2.5" fill="#512f2d"/>
      <path fill="#ffe4a8" d="M-3-15q2-5 5-2l1 2Z"/>
    </g>`;
  }
  function square() {
    return `${sky("#69bbb9", "#ffe4a3", 89, 29, 21)}
    <path fill="#72a092" d="M0 25 45 34 63 31 130 47 157 39 205 46 267 23 301 29 364 10V77H0Z"/>
    <path fill="#366e60" d="M0 37q11-13 30 0 8-7 18 2 21-4 33 11 12-10 35 0l145 4q17-13 29-8 9-15 25-12 11-14 21-9 12-9 30-7v60H0Z"/>
    ${birds(122, 18, 0.66)}${house(6, 70, 1.15)}${house(60, 68, 0.87)}${house(278, 64, 0.93)}
    ${palm(69, 62, 0.68)}${palm(308, 62, 0.72)}${palm(324, 58, 0.55)}
    <path fill="#f6c880" d="M0 68H364V112H0Z"/>
    <path fill="#db914e" d="M0 79h301L151 91 0 88Zm364 6-192 23 192-6ZM0 95h61l73 17H0Z"/>
    <path fill="#d58b53" d="M99 48h163v29H99Z"/>
    <path fill="#593536" d="M106 78V49h151v29Z"/>
    <path stroke="#ffda91" stroke-width="4" stroke-dasharray="3 13" d="M101 52h166"/>
    <path stroke="#f6bd6b" stroke-width="24" stroke-dasharray="3 12" d="M103 65h156"/>
    <path fill="#ffce76" d="M128 36V23h101v12Z"/>
    <path stroke="#6b3b34" stroke-width="6" stroke-dasharray="2 2" d="M128 28h102"/>
    <path fill="#853f32" d="M117 25l12-10h94l17 10ZM88 54l35-22h110l43 22Z"/>
    <path fill="#d66232" d="M115 23l14-10h95l16 10ZM87 51l35-21h114l39 21Z"/>
    <path fill="#ee833c" d="M87 50l35-20h114l-10 7L114 50Z"/>
    <path stroke="#ffd681" stroke-width="1.5" d="M122 30h114M129 13h94M88 51h186"/>
    <path fill="#ffdf94" d="M144 78V49l34-29 34 29v29Z"/>
    <path fill="#8d422e" d="M136 52l42-35 42 35h-9l-33-28-33 28Z"/>
    <path fill="#773637" d="M158 78V62a20 20 0 0 1 40 0v16Z"/>
    <path fill="#382e30" d="M162 78V64a16 16 0 0 1 32 0v14Z"/>
    <path fill="#b55b38" d="M168 39l10-9 10 9Z"/>
    <path fill="#ffd999" d="M147 78h8V53h-8Zm54 0h8V53h-8Z"/>
    <path fill="none" stroke="#633631" stroke-width=".7" d="M10 26q43 24 118-2m111 0q68 20 119-3"/>
    <path fill="#c64732" d="M45 35l4 7 3-7Zm38-1 5 6 2-7Zm180-4 2 7 5-6Zm61 2 5 6 2-7Z"/>
    <path fill="#fff099" d="M30 33l2 7 4-6Zm31 2 4 7 4-7Zm39-5 5 6 2-7Zm181 3 3 7 4-7Zm21 0 4 7 4-7Z"/>
    ${awning(77, 82, 0.82, "#168187")}${awning(120, 81, 0.95, "#de4f39")}${awning(237, 82, 0.91, "#389677")}${awning(283, 80, 0.93, "#e7891e")}
    ${walker(169, 80, 0.68, "#f7bd4c")}${walker(184, 82, 0.8, "#d85438")}
    ${walker(93, 88, 0.94, "#fee099")}${walker(142, 91, 1.06, "#2c6e7c")}${walker(135, 90, 0.77, "#ce4829")}
    ${walker(219, 88, 0.82, "#f4a61f")}${walker(255, 91, 1.03, "#a24632")}
    ${awning(35, 101, 1.45, "#cf4434")}${awning(91, 103, 1.28, "#e7961c")}
    ${awning(291, 101, 1.28, "#247f81")}${awning(347, 99, 1.39, "#d85332")}
    ${walker(201, 102, 1.49, "#17777a")}${walker(211, 100, 1.28, "#e35035")}${walker(111, 108, 1.53, "#216557")}${walker(282, 106, 1.28, "#e7833c")}
    ${palm(6, 104, 1.38)}${palm(342, 110, 1.6)}
    <path fill="#174640" d="M0 90q13-6 27 9 14-9 26 3 17-5 24 10H0ZM306 112q0-12 14-11 10-10 19-4 6-12 25-11v26Z"/>`;
  }
  function paddies() {
    return `${sky("#78c8d1", "#fff4bf", 249, 29, 18)}
    <path fill="#80b3a5" d="M0 21 24 18 52 28 76 25 126 36 154 33 212 43 244 39 279 42 317 26 347 30 364 18V58H0Z"/>
    <path fill="#497f67" d="M0 24q45 8 68 13l45 2q20-10 46 1t62 5l49 1q14-9 28-8 12-6 27-1l39-11v31H0Z"/>
    ${birds(204, 21, 0.84)}
    <path fill="#abc451" d="M0 47H364V112H0Z"/>
    <g stroke="#708842" stroke-width="1.7" stroke-linejoin="round">
      <path fill="#e1cf55" d="M0 50l89-3 53 5-131 6Zm193 1 115-4 14 7-102 5Zm39 25 132-16v20l-95 6Z"/>
      <path fill="#9dd3c1" d="M0 59l95-4 46 6L0 77Zm102-5 61-2 39 6-51 4Zm128 9 134-11v6L247 70Z"/>
      <path fill="#61aea0" d="M0 79l159-16 32 7L0 100Zm281 12 83-6v27H335Z"/>
      <path fill="#76a043" d="M0 102l149-22-78 32H0Zm80 10 83-34 51-7-55 41ZM174 112l47-31 60 31Z"/>
      <path fill="#bbd956" d="M196 112l39-22 44 22Z"/>
    </g>
    <path fill="none" stroke="#477f47" stroke-width="2.2" stroke-dasharray="1.2 2.4" d="M34 101l88-16m-72 19 67-14m-54 15 42-9m4 15 58-31m-40 31 51-33m-37 33 46-34M247 73l93-11m-85 13 71-9m-64 11 57-8"/>
    <path fill="#fffaac" d="M0 77l124-14-50 7Zm113-22 49-2 19 3-21-1Zm126 9 125-11-89 10Zm27 14 98-13v2Zm-93 34 53-36 6 1-51 35Z"/>
    <path fill="#c4984d" d="M183 47l43 11-10 6 121 48h-54l-91-49 14-5-32-11Z"/>
    <path fill="#238b93" d="M182 47l40 11-10 6 115 48h-36l-94-49 13-5-33-11Z"/>
    <path fill="#a2e3cb" d="M182 47l38 11-12 6 107 48h-18l-99-49 14-5-35-11Z"/>
    <path fill="none" stroke="#f3f5c2" stroke-width="1.4" d="M212 67h5m8 6h8m2 6h12m7 9h15m4 10h13m1 7h17M21 86l75-10m-37 12 55-10m223 19 24-1"/>
    <path fill="#44764a" d="M44 51q9-14 24-8 12-14 29-7 11-6 20 1 11-12 23 1 12-4 16 8Z"/>
    ${palm(86, 46, 0.54)}${palm(145, 47, 0.41)}${house(88, 49, 0.85)}${house(123, 47, 0.56)}
    <path fill="#815332" d="M216 80l50-6v4l-50 7Z"/>
    <path stroke="#684328" stroke-width="2" d="M221 75v12m12-13v12m17-14v12m12-14v12M219 76l45-5"/>
    <path fill="#256055" d="M0 72q10-2 18 9 12-4 19 10 23-5 29 10 20-6 31 11H0ZM314 112q1-13 15-13 0-9 12-12 2-12 23-14v39Z"/>
    ${palm(19, 103, 1.32)}${palm(46, 99, 0.84)}${palm(343, 106, 1.21)}`;
  }

  function pine(x, y, s, color) {
    return `<path transform="translate(${x} ${y}) scale(${s})" fill="${color}"
      d="M-1 0v-7l-14 3 8-11-6 2 9-14-6 2 7-13-4 1 7-18 7 19-4-2 7 15-6-4 9 15-6-3 9 12L1-7v7Z"/>`;
  }
  function ridge() {
    return `${sky("#8fabc9", "#fbd0ae", 117, 28, 22)}
    <path fill="#8992a8" d="M0 19 29 11 67 34 88 23 104 31 130 40 158 18 174 23 211 9 233 28 273 39 320 12 364 34V77H0Z"/>
    <path fill="#615b75" d="M134 56 184 25 194 24 226 3 241 17 247 15 266 30 277 27 321 59Z"/>
    <path fill="#4a516a" d="M224 16l-6 28 11-11-3 10 16-22-9 4m15-3 2 17 9-5Z"/>
    <path fill="#d08a75" d="M134 56 184 25 194 24 226 3 211 23 208 32 191 35 179 45Zm84-24 13-21 2 11Zm12 11 17-28-3 14Zm30-4 17-12-5 9Z"/>
    <path fill="#ffcc93" d="M184 25 194 24 226 3 212 17 200 22 194 28Zm57 0 6-10-2 9Z"/>
    <path fill="#4c6676" d="M0 15 17 24 41 22 83 46 99 42 129 51 149 53 198 65 270 49 307 26 322 27 364 6V85H0Z"/>
    <path fill="#ffedce" opacity=".62" d="M0 35q68-5 99 6l83 7-86-3Zm146 6 62-4q34-9 85-1l71-4-90 9Zm-32 19 69-9 95-1-106 12Z"/>
    <path fill="#2d5556" d="M0 32q31-3 88 21l80 12 85-14 48-5 63-20v86H0Z"/>
    <path fill="#75904e" d="M0 46q43 0 86 13t113 12l-71 41H0Z"/>
    <path fill="none" stroke="#dcbe68" stroke-width="3" d="M0 49c48-3 98 27 169 19M0 58c58-2 88 21 161 17M0 66c47-2 86 21 150 17M0 77c58 2 80 20 123 16"/>
    <path fill="#416853" d="M90 112q25-40 112-48c68-4 96-20 162-26v74Z"/>
    <path fill="#c6bd60" d="M88 112q28-37 116-40c67-3 109-26 160-25v5c-59-1-102 24-163 24q-69 1-102 36Z"/>
    <path fill="#a4b853" d="M113 112q15-24 95-29c73-5 127-27 156-25v6c-39 1-94 24-160 25q-56 1-77 23Z"/>
    <path fill="#91ab51" d="M139 112q9-14 74-16c56-1 102-23 151-23v10c-57 0-98 23-155 22l-40 7Z"/>
    <path fill="none" stroke="#edcd7e" stroke-width="1.5" d="M101 100q31-25 87-27t90-11M125 101q24-17 84-18t93-14M151 106q10-8 65-10t94-15"/>
    ${birds(87, 22, 0.58)}${pine(275, 53, 0.58, "#244e4a")}${pine(262, 56, 0.42, "#204b4b")}
    ${pine(308, 49, 0.71, "#1a4744")}${house(271, 57, 0.81)}${house(249, 62, 0.52)}
    <path fill="#ffd58d" d="M278 56q-68 4-70 10t32 5q43 4-23 11t-38 16q17 7-7 14h12q21-8 0-16t41-12q61-7 19-15l-29-2q3-4 66-10Z"/>
    <path fill="none" stroke="#34544a" stroke-dasharray="1.6 3.2" stroke-width="2.5" d="M117 103q23-21 73-25m42-4q43-4 82-15m-174 49q12-9 61-16m53-5q51-11 71-16M23 56q34 3 71 13m-56-1 55 14"/>
    <path fill="#214846" d="M0 82q25-11 71 8l83 22H0Zm221 30q12-9 52-14t91-29v43Z"/>
    ${pine(51, 96, 0.91, "#1a4540")}${pine(76, 100, 0.61, "#183939")}${pine(16, 105, 1.52, "#103a3b")}
    ${pine(321, 100, 0.89, "#234f45")}${pine(352, 102, 1.45, "#183c3c")}${pine(289, 111, 0.55, "#143f3c")}`;
  }
  const paint = { eastmere: quay, marindi: square, odrena: paddies, orvan: ridge };
  if (!Object.hasOwn(paint, mode)) throw Error("Unknown postcard");
  return `<svg class="villageArt" viewBox="0 0 364 112" aria-hidden="true" focusable="false" xmlns="http://www.w3.org/2000/svg">
    ${paint[mode]()}
  </svg>`;
}
