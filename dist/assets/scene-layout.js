// Each named Base asset moves as a group. Animation keeps its original child layer.
export function registerSceneAssets({THREE,layout,base,statues,manifest={}}){
 const wrappers=[];
 const add=(id,source,name,category)=>{if(!source?.parent||layout.items.has(id))return;const parent=source.parent,group=new THREE.Group();group.name='LAYOUT_'+id;parent.add(group);group.add(source);wrappers.push({group,source,parent});layout.register(id,{group,name,category,space:'world-offset',bounds:{minX:-200,maxX:200,minY:-20,maxY:120,minZ:-200,maxZ:200}});};
 for(const entry of base.REG)add('base-'+entry.id,entry.g,manifest[entry.id]?.name||entry.id,'base');
 for(const entry of statues.entries)add('statue-'+entry.id,entry.g,entry.name+' statue','statue');
 return {dispose(){for(const {group,source,parent}of wrappers){parent.add(source);group.parent?.remove(group);}wrappers.length=0;}};
}
