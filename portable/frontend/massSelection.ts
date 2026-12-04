export type Material = {name:string; density:number};
type Part = {name:string; part:number; kg:number; group?:number};
export type MassNode = Part | {name:string; children:MassNode[]};
export type MassModel = {name:string; nodes:MassNode[]; preview?:string; preview_error?:string};

export type TreeRow = {id:string; name:string; first:number; end:number; children:TreeRow[]; bundle?:boolean};
export type MassLeaf = Part & {key:string};
export function newMassView(){
  return {active:0,expanded:new Set<string>(),grouped:false,overrides:new Map<string,Material>()};
}

// Group only sibling occurrences that share the name and a verified CAD BOM group.
export function indexModel(model:MassModel, modelIndex:number, grouped=false) {
  const leaves:MassLeaf[] = [], names=new Map<number,string>();
  const labels=new Set<string>(), repeated=new Set<string>();
  function visit(nodes:MassNode[],name:string,id:string,bundle=false):TreeRow{
    const first=leaves.length, children:TreeRow[]=[];
    const batches=new Map<string,Part[]>();
    if(grouped && !bundle){
      for(const node of nodes){
        if('part' in node && node.group!==undefined){
          const key=node.group+'/'+node.name;
          if(!batches.has(key))batches.set(key,[]);
          batches.get(key)!.push(node);
        }
      }
    }
    nodes.forEach((node,i)=>{
      if('children' in node){children.push(visit(node.children,node.name,id+'/'+i));return;}
      const batch=batches.get(node.group+'/'+node.name);
      if(batch && batch.length>1){
        if(node===batch[0])children.push(visit(batch,node.name,id+'/group-'+node.part,true));
        return;
      }
      if(labels.has(node.name))repeated.add(node.name);
      labels.add(node.name);names.set(node.part,node.name);
      const n=leaves.length;
      leaves.push({...node,key:modelIndex+'/'+node.part});
      children.push({id:'part-'+node.part,name:node.name,first:n,end:n+1,children:[]});
    });
    return {id,name,first,end:leaves.length,children,bundle};
  }
  const root=visit(model.nodes,model.name,'root');
  return {root,leaves,names,repeated};
}

export function massKg(leaf:MassLeaf, baseDensity:number, overrides:Map<string,Material>){
  const material=overrides.get(leaf.key);
  return material ? leaf.kg*(material.density/baseDensity) : leaf.kg;
}
export function selectionTotals(leaves:MassLeaf[], excluded:Set<string>, baseDensity=1, overrides=new Map<string,Material>()) {
  const kg=[0],count=[0];
  let allKg=0;
  for(const leaf of leaves){
    const value=massKg(leaf,baseDensity,overrides), selected=!excluded.has(leaf.key);
    allKg+=value;
    kg.push(kg[kg.length-1]+(selected?value:0));count.push(count[count.length-1]+Number(selected));
  }
  return {kg,count,allKg};
}
export function selectedCsv(models:MassModel[], excluded:Set<string>, partial=false,
  base:Material={name:'',density:0}, overrides=new Map<string,Material>(), grouped=false) {
  const lines=['Model;Podzłożenie;Część;Nr wystąpienia;Masa łączna [kg];Ilość [szt.];Materiał;Gęstość [kg/m³]'];
  const number=new Intl.NumberFormat('pl-PL',{useGrouping:false,maximumFractionDigits:9});
  const field=(s:string)=>'"'+(/^[\s]*[=+@-]/.test(s) ? "'" : '')+s.replaceAll('"','""')+'"';
  let total=0;
  models.forEach((model,modelIndex)=>{
    const {root,leaves}=indexModel(model,modelIndex,grouped);
    function write(row:TreeRow,path:string[]){
      if(row.children.length && !row.bundle){
        for(const child of row.children)write(child,row===root?path:[...path,row.name]);
        return;
      }
      const bins=new Map<string,{material:Material;ids:number[];kg:number}>();
      for(let i=row.first;i<row.end;i++){
        const leaf=leaves[i];if(excluded.has(leaf.key))continue;
        const material=overrides.get(leaf.key)??base;
        const key=JSON.stringify([material.name,material.density]);
        const bin=bins.get(key)??{material,ids:[],kg:0};
        bin.ids.push(leaf.part+1);bin.kg+=massKg(leaf,base.density,overrides);bins.set(key,bin);
      }
      for(const {material,ids,kg} of bins.values()){
        total+=kg;
        lines.push([field(model.name),field(path.join(' / ')),field(row.name),ids.join(', '),number.format(kg),ids.length,field(material.name),material.density>0?number.format(material.density):''].join(';'));
      }
    }
    write(root,[]);
  });
  lines.push((partial?'Suma częściowa (zmierzone bryły)':'Suma')+';;;;'+number.format(total)+';;;');
  return '\uFEFF'+lines.join('\r\n')+'\r\n';
}
