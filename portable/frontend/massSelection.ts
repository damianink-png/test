export type MassNode = {name:string; part:number; kg:number} | {name:string; children:MassNode[]};
export type MassModel = {name:string; nodes:MassNode[]; preview?:string; preview_error?:string};

export type TreeRow = {id:number; name:string; first:number; end:number; children:TreeRow[]};
export type MassLeaf = {part:number; kg:number; key:string};

// Each branch spans a contiguous range in its own model's occurrence list.
export function indexModel(model:MassModel, modelIndex:number) {
  const leaves:MassLeaf[] = [];
  const names = new Map<number,string>();
  const labels = new Set<string>(), repeated = new Set<string>();
  let nextId = 0;
  function visit(node:MassNode):TreeRow {
    const id = nextId++, first = leaves.length;
    const children = 'children' in node ? node.children.map(visit) : [];
    if ('part' in node) {
      if(labels.has(node.name)) repeated.add(node.name);
      labels.add(node.name);
      names.set(node.part,node.name);
      leaves.push({part:node.part, kg:node.kg, key:modelIndex+'/'+node.part});
    }
    return {id, name:node.name, first, end:leaves.length, children};
  }
  const root = visit({name:model.name, children:model.nodes});
  return {root, leaves, names, repeated};
}

export function selectionTotals(leaves:MassLeaf[], excluded:Set<string>) {
  const kg = [0], count = [0];
  for (const leaf of leaves) {
    const selected = !excluded.has(leaf.key);
    kg.push(kg[kg.length-1] + (selected ? leaf.kg : 0));
    count.push(count[count.length-1] + Number(selected));
  }
  return {kg, count};
}

export function selectedCsv(models:MassModel[], excluded:Set<string>, partial=false) {
  const lines=['Model;Podzłożenie;Część;Nr wystąpienia;Masa [kg]'];
  const number=new Intl.NumberFormat('pl-PL',{useGrouping:false,maximumFractionDigits:9});
  const field=(s:string)=>'"'+(/^[\s]*[=+@-]/.test(s) ? "'" : '')+s.replaceAll('"','""')+'"';
  let total=0;
  models.forEach((model, modelIndex)=>{
    function append(node:MassNode, path:string[]){
      if ('children' in node) {
        for(const child of node.children) append(child,[...path,node.name]);
      } else if(!excluded.has(modelIndex+'/'+node.part)){
        total+=node.kg;
        lines.push([field(model.name),field(path.join(' / ')),field(node.name),node.part+1,number.format(node.kg)].join(';'));
      }
    }
    for(const node of model.nodes) append(node,[]);
  });
  lines.push((partial?'Suma częściowa (zmierzone bryły)':'Suma')+';;;;'+number.format(total));
  return '\uFEFF'+lines.join('\r\n')+'\r\n';
}
