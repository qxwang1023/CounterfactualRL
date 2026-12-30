/* A detached template with a closed vocabulary. Only validated local elements
 * can enter the document. Numerical expressions like "< 1" remain text.
 */
const QuotaMarkup = (win,Q) => {
  "use strict";
  const words=text=>new Set(text.split(/\s+/));
  const html=words(`a article b button caption dd details div dl dt h2 h3 h4 i input li option p
    section small span strong summary table tbody td th thead tr ul`);
  const drawing=words("svg rect text circle path");
  const attrs=words(`aria-controls aria-current aria-hidden aria-label aria-live aria-pressed
    class data-cell data-change data-example data-lag data-method data-role data-row data-rule
    data-shift data-stage data-tab data-ticket disabled href id max min open role scope selected
    step style tabindex title type value`);
  const svgAttrs=words(`class aria-label role viewBox x y cx cy d fill r rx width height font-size
    font-weight stroke stroke-linecap stroke-width text-anchor`);
  const localIds=words("lag lagNext lagPrev currentFrame goCase");
  const parser=new win.DOMParser();
  function validate(node) {
    const svg=node.namespaceURI==="http://www.w3.org/2000/svg";
    const tag=node.localName;
    Q.check((svg?drawing:html).has(tag) &&
      (svg || node.namespaceURI==="http://www.w3.org/1999/xhtml"),"display tag");
    for (const {name,value} of node.attributes) {
      Q.check((svg?svgAttrs:attrs).has(name),"display field");
      if (name==="href") Q.check(tag==="a" && value==="#overview","display link");
      if (name==="id") Q.check(localIds.has(value),"display identifier");
      if (name==="style") Q.check(/^(?:left:[\d.e+-]+%;?)?(?:width:[\d.e+-]+%;?)?$/.test(value),
        "chart coordinates");
      if (name==="fill" || name==="stroke")
        Q.check(/^(?:#[a-fA-F0-9]{6}|white|none)$/.test(value),"map color");
      if (name==="type") Q.check(tag==="input" && value==="range" || tag==="button" && value==="button",
        "control type");
    }
  }
  function replace(target,string) {
    if (!string) {target.replaceChildren();return;}
    const detached=parser.parseFromString("<template>"+string+"</template>","text/html");
    const holder=detached.head.firstElementChild;
    Q.check(holder?.localName==="template" && detached.head.childElementCount===1 &&
      !detached.body.hasChildNodes(),"display root");
    const fragment=holder.content;
    for (const child of fragment.querySelectorAll("*")) validate(child);
    target.replaceChildren(fragment);
  }
  return {replace};
};
if (typeof module==="object" && module.exports) module.exports=QuotaMarkup;
