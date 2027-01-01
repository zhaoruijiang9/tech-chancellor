"use strict";

// Split a query once per input event. Keep file names and repository names literal.
// Match longer phrases first so "代码结构图" stays together.
const SEARCH_WORDS = [
  ['录音','语音','音频'], ['转写','转录','听写','转成文字','转文字','变成文字','转换成文字'],
  ['截图','截屏'], ['识字','文字识别','识别文字','ocr'],
  ['文献','论文'], ['引文','引用'], ['找论文','查论文','检索论文','论文检索','查文献','文献检索','检索文献','找文献'],
  ['合并','合成一份','合为一份','拼成一份'], ['整理','清理'],
  ['画图','画成图','绘图'], ['结构图','架构图','结构画成图'], ['代码结构图','代码架构图','项目结构图','项目架构图','项目结构画成图'],
  ['表格','工作簿','excel','xlsx'], ['幻灯片','ppt','pptx'], ['开销','成本']
];
const SEARCH_ALIASES = new Map(SEARCH_WORDS.flatMap(group=>group.map(word=>[word,group])));
const SEARCH_PHRASES = new RegExp('('+[...SEARCH_ALIASES.keys()].sort((a,b)=>b.length-a.length).join('|')+')','gu');
const WORD_BREAKS = typeof Intl.Segmenter==='function'?new Intl.Segmenter('zh',{granularity:'word'}):null;

function searchParts(term) {
  if (SEARCH_ALIASES.has(term)) return [SEARCH_ALIASES.get(term)];
  if (!/[\u3400-\u9fff]/.test(term) || /[./\\]/.test(term)) return [[term]];
  const core=term.replace(/^(?:请|帮我|给我|我想|如何|怎么|把|将)+(?=.{2})/u,'');
  return core.split(SEARCH_PHRASES).filter(Boolean).flatMap(part=>{
    if (SEARCH_ALIASES.has(part)) return [SEARCH_ALIASES.get(part)];
    if (!WORD_BREAKS||part.length<4) return [[part]];
    const words=Array.from(WORD_BREAKS.segment(part),x=>x.segment);
    return words.some(word=>word.length>=2)?words.map(word=>[word]):[[part]];
  });
}

// Exact phrases, all space-separated terms, then ordinary Chinese wording in any order.
// All terms must match. Neither user input nor project data is evaluated as a pattern.
function searchScore(query) {
  const q=String(query||'').normalize('NFKC').trim().toLowerCase();
  if (!q) return ()=>1;
  const terms=q.split(/\s+/);
  const parts=q.length<=128?terms.flatMap(searchParts):[];
  const canonical=value=>value.replace(SEARCH_PHRASES,word=>SEARCH_ALIASES.get(word)[0]);
  const phrase=parts.length>1&&terms.length===1?canonical(q):'';
  return text=>{
    const value=String(text).normalize('NFKC').toLowerCase();
    if (value===q) return 4;
    if (value.includes(q)) return 3;
    if (terms.length>1&&terms.every(term=>value.includes(term))) return 2;
    if (!parts.length||!parts.every(group=>group.some(word=>value.includes(word)))) return 0;
    return phrase&&canonical(value).includes(phrase)?2:1;
  };
}

// Exact titles and repository names come first. For broader searches, put
// matching tools and methods ahead of archived titles and body-only hits.
function rankedMatches(entries, score) {
  const hits=[];
  for (const item of entries) {
    const title=score(item.title);
    const exact=title===4 || (item.source && score(item.source)===4);
    const strength=title || score([item.title,item.type,item.text,item.source].join(' '));
    if (!strength) continue;
    const priority=exact?4:title&&item.preferred?3:title?2:1;
    hits.push({item,priority,strength});
  }
  return hits.sort((a,b)=>b.priority-a.priority||b.strength-a.strength).map(hit=>hit.item);
}
