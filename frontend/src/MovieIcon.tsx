// Static, self-contained artwork. Only a stable ID is saved with the profile.
export const icons = {
  tyler:'Tyler Durden', deadpool:'Deadpool', tony:'Tony Stark', batman:'Batman',
  neo:'Neo', wolverine:'Wolverine', harry:'Harry Potter', spider:'Spider-Man',
  wednesday:'Wednesday', barbie:'Barbie', wonder:'Wonder Woman', joker:'Joker',
};
type Icon = keyof typeof icons;
type Palette = [string,string,string,string];
const colors:Record<Icon,Palette> = {
  tyler:['#ffc956','#efab77','#9e4826','#bb1f27'],deadpool:['#851c2f','#df3040','#161621','#191923'],
  tony:['#63c8da','#e69e64','#321723','#a41f2e'],batman:['#ffbd38','#dea36d','#141a2a','#141a2a'],
  neo:['#54ba8b','#dda07b','#10171e','#10171e'],wolverine:['#3383bf','#da9569','#191828','#ffc32a'],
  harry:['#80334e','#f8bb8b','#311e27','#292235'],spider:['#4a9cea','#ef3b43','#18182c','#16418f'],
  wednesday:['#9d91c6','#e0b199','#191529','#242032'],barbie:['#ec51a1','#f0a687','#ffe69a','#f32480'],
  wonder:['#399fae','#e69765','#281521','#b51638'],joker:['#773c9c','#e8e6d7','#1c633e','#43245f'],
};

export function MovieIcon({id}:{id:Icon}) {
  const [bg,skin,hair,coat]=colors[id];
  const mask=id==='deadpool'||id==='spider';
  const glasses=id==='tyler'||id==='tony'||id==='neo';
  const long=id==='wonder'||id==='barbie'||id==='wednesday';
  const hood=id==='batman'||id==='wolverine';
  return <svg viewBox="0 0 100 100" aria-hidden="true">
    <rect width="100" height="100" fill={bg}/>
    <path fill="#fff" opacity=".15" d="M0 0h88L0 88zm0 98L98 0h2v10L10 100H0z"/>
    {long&&<path fill={hair} d="M15 94Q21 73 18 45T50 8Q84 7 82 43T89 93Z"/>}
    <path fill={coat} d="M1 101Q4 84 21 80L40 73H60L79 80Q96 84 99 101"/>
    <path fill={mask?skin:coat} d="M21 100L36 78L37 62H63L64 78L79 100"/>
    {!mask&&<path fill={skin} d="M39 61H61V78L50 90L39 78Z"/>}
    {id==='tyler'&&<path fill="#ff5145" d="M19 87L22 69L38 75L47 100L29 91L33 88ZM81 87L78 69L62 75L53 100L71 91L67 88Z"/>}
    {id==='tony'&&<path fill="#ffd36b" d="M20 80L44 93H56L80 80L69 95H58L55 100H45L42 95H31Z"/>}
    {id==='neo'&&<path fill="#22323e" d="M20 72L49 82H51L80 72L72 100H28Z"/>}
    {id==='wednesday'&&<path fill="white" d="M36 76L50 86L64 76L70 82L59 96L50 87L41 96L30 82Z"/>}
    <path fill={skin} d="M22 43Q19 11 50 10Q81 11 78 43L73 63Q71 69 57 78Q50 82 43 78Q29 69 27 63Z"/>
    <path fill="#4a112e" opacity=".2" d="M50 12Q81 10 78 43L73 63Q71 69 57 78L50 80L53 63L50 60L55 57L50 45Z"/>
    {mask?<g>
      {id==='spider'?<path stroke="#631d35" fill="none" strokeWidth="1.25" d="M50 10V79M28 20L50 48L72 20M22 39L50 48L78 39M26 60L50 48L74 60M34 71L50 48L66 71M27 23Q40 27 50 18Q60 27 73 23M23 35Q37 38 50 30Q63 38 77 35M28 63Q39 59 50 65Q61 59 72 63M34 71Q41 67 50 74Q59 67 66 71"/>:
      <path fill="#1e1924" d="M25 24Q46 29 47 49Q44 65 30 64Q19 44 25 24M75 24Q54 29 53 49Q56 65 70 64Q81 44 75 24"/>}
      <path fill="white" stroke="#191624" strokeWidth={id==='spider'?4:2} d={id==='spider'?'M26 33L46 49Q32 67 26 33M74 33L54 49Q68 67 74 33':'M29 42L45 47Q34 55 29 42M71 42L55 47Q66 55 71 42'}/>
    </g>:<>
      {hood?<g>
        <path fill={id==='batman'?hair:coat} d="M19 44L21 3L34 15Q50 7 66 15L79 3L81 44L73 65L66 57L50 60L34 57L27 65Z"/>
        <path fill={hair} d="M7 10L45 39L50 58L55 39L93 10L72 59L50 62L28 59Z"/>
        <path fill="white" d="M27 40L44 47L34 48ZM73 40L56 47L66 48Z"/>
      </g>:<>
        <path fill={hair} d={id==='tyler'?'M21 47L14 24L24 26L17 10L33 17L31 5L43 13L52 1L56 11L73 5L69 16L83 13L76 24L84 22L77 46L69 28L58 23L45 30L48 22L29 29Z':
          id==='harry'?'M21 47Q7 16 38 11Q65 -4 83 26L77 46L68 29L60 39L55 24L35 40L38 29L25 39Z':
          long?'M20 55Q10 10 50 8Q90 10 80 55L71 35Q56 31 50 19Q44 31 29 35Z':
          'M22 48L15 25L24 26Q30 3 59 9L72 5L68 15L82 20L77 48L69 30L61 25L40 30L28 28Z'}/>
        {id==='wonder'&&<path fill="#ffcc47" d="M22 26L43 31L50 24L57 31L78 26L74 35L50 41L26 35Z"/>}
        {glasses?<g fill={id==='tyler'?'#9c1427':id==='tony'?'#244c63':'#101119'} stroke="#281724" strokeWidth="2.4">
          <path d="M22 42Q35 39 47 43Q48 57 33 54Q26 53 22 42M78 42Q65 39 53 43Q52 57 67 54Q74 53 78 42M47 44H53"/>
          <path stroke="white" opacity=".6" d="M28 44L35 43M59 44L66 43"/>
        </g>:<g fill="#251925">
          <path d="M29 41L44 43L43 40L32 38ZM71 41L56 43L57 40L68 38Z"/>
          <circle cx="37" cy="47" r="2.6"/><circle cx="63" cy="47" r="2.6"/>
          {id==='harry'&&<g fill="none" stroke="#30202b" strokeWidth="2.7"><circle cx="36" cy="47" r="11"/><circle cx="64" cy="47" r="11"/><path d="M47 46H53"/></g>}
          {id==='joker'&&<path fill="#236375" d="M31 45L37 32L43 45ZM57 45L63 32L69 45ZM33 50L37 59L41 50ZM59 50L63 59L67 50Z"/>}
        </g>}
      </>}
      <path fill="none" stroke={long||id==='joker'?'#a91a3e':'#713632'} strokeLinecap="round" strokeWidth={id==='joker'?5:2.2} d={id==='joker'?'M31 59Q50 78 69 59':id==='barbie'||id==='tyler'?'M42 64Q50 70 59 62':'M44 65H56'}/>
      {id==='tony'&&<path fill={hair} d="M26 53L34 68L41 73L42 69L58 69L59 73L66 68L74 53L70 69L57 79H43L30 69ZM36 65L43 58H57L64 65L54 62H46Z"/>}
      {id==='harry'&&<path fill="#efaf27" d="M37 78L50 84L63 78L59 95L50 99L41 95Z"/>}
    </>}
  </svg>;
}
