#!/usr/bin/python3
"""Compile 620 track/drain code against lifetime mocks.

620 merges root/submapping teardown into iovaspaceDestroyMapping_IMPL and no
longer unlinks the mapping from the memdesc there. The drain therefore must
remove the IOVAMAPPING from pPhysMemDesc->iommuMappings before destroying it.
"""
from pathlib import Path
import argparse,re,subprocess,tempfile
p=argparse.ArgumentParser();p.add_argument('--source',type=Path,required=True);a=p.parse_args()
s=(a.source/'src/nvidia/src/kernel/mem_mgr/io_vaspace.c').read_text()
def extract(name):
 m=re.search(r'(?:static )?void\n'+re.escape(name)+r'\s*\(',s)
 if not m:raise ValueError(name)
 brace=s.index('{',m.end());end=brace+1;depth=1
 while depth:depth+=(s[end]=='{')-(s[end]=='}');end+=1
 return s[m.start():end]+'\n'
if '_iovaspaceDestroyRootMapping'in s:raise ValueError('610 destroy helpers present; use check_lifetime.py')
pre=r'''
#include <assert.h>
#include <stdint.h>
#include <stdlib.h>
#include <stdio.h>
typedef uint32_t NvU32;typedef uint64_t NvU64;
#define RMCFG_FEATURE_PLATFORM_UNIX 1
#define RMCFG_FEATURE_MODS_FEATURES 0
#define NVCPU_IS_ARM 0
#define NV_ASSERT assert
#define NV_PRINTF(...) ((void)0)
#define LEVEL_INFO 1
typedef struct OBJGPU{unsigned eligible;struct{NvU32 iovaspaceId;}busInfo;}OBJGPU;
#define GPU_GET_KERNEL_BUS(g) ((void*)(g))
static int kbusFullBar1P2PEligible(OBJGPU*g,void*b){(void)b;return g&&g->eligible==1;}
static int kbusDynamicBar1P2PEligible(OBJGPU*g){return g&&g->eligible==2;}
typedef struct ListNode{struct ListNode*prev,*next;}ListNode;
struct MEMORY_DESCRIPTOR;
typedef struct IOVAMAPPING{unsigned iovaspaceId,refcount;struct MEMORY_DESCRIPTOR*pPhysMemDesc;ListNode node;struct IOVAMAPPING*pFullBar1VasPrev,*pFullBar1VasNext;}IOVAMAPPING,*PIOVAMAPPING;
typedef struct{ListNode base;}IOVAMAPPING_LIST;
typedef struct MEMORY_DESCRIPTOR{IOVAMAPPING_LIST iommuMappings;NvU64 Size;int pages_alive;}MEMORY_DESCRIPTOR,*PMEMORY_DESCRIPTOR;
typedef struct{NvU64 mappingCount;PIOVAMAPPING pFullBar1RootMappings;}OBJIOVASPACE;
static OBJIOVASPACE vas[2];static unsigned unmapped[2];static int dma_identity_alive[2]={1,1};
static OBJIOVASPACE*iovaspaceFromId(unsigned id){return id<2?&vas[id]:NULL;}
static void listRemove(IOVAMAPPING_LIST*l,PIOVAMAPPING m){
 ListNode*n=&m->node;(void)l;assert(n->prev&&n->next);n->prev->next=n->next;n->next->prev=n->prev;n->prev=n->next=NULL;
}
static void iovaspaceDestroyMapping(OBJIOVASPACE*v,PIOVAMAPPING m);
'''
main=r'''
static void iovaspaceDestroyMapping(OBJIOVASPACE*v,PIOVAMAPPING m){
 assert(m->node.prev==NULL&&m->node.next==NULL); /* drain unlinked before destroy */
 _iovaspaceUntrackFullBar1Root(v,m);
 assert(v->mappingCount>0);v->mappingCount--;
 assert(dma_identity_alive[m->iovaspaceId]);assert(m->pPhysMemDesc->pages_alive);
 unmapped[m->iovaspaceId]++;free(m);
}
static void md_init(PMEMORY_DESCRIPTOR md){md->iommuMappings.base.prev=md->iommuMappings.base.next=&md->iommuMappings.base;}
static void list_insert(IOVAMAPPING_LIST*l,PIOVAMAPPING m){
 m->node.prev=&l->base;m->node.next=l->base.next;l->base.next->prev=&m->node;l->base.next=&m->node;
}
static PIOVAMAPPING add(OBJGPU*g,PMEMORY_DESCRIPTOR md){
 PIOVAMAPPING m=calloc(1,sizeof(*m));m->refcount=1;m->iovaspaceId=g->busInfo.iovaspaceId;m->pPhysMemDesc=md;
 list_insert(&md->iommuMappings,m);vas[m->iovaspaceId].mappingCount++;
 _iovaspaceTrackFullBar1Root(&vas[m->iovaspaceId],m,g);return m;
}
int main(void){
 OBJGPU gpu[2]={{.eligible=1,.busInfo={0}},{.eligible=2,.busInfo={1}}};
 MEMORY_DESCRIPTOR shared={.Size=0x200000,.pages_alive=1},extra={.Size=0x200000,.pages_alive=1},native={.Size=4096,.pages_alive=1};
 md_init(&shared);md_init(&extra);md_init(&native);
 /* Ineligible mappings stay outside the tracker. */
 gpu[0].eligible=0;PIOVAMAPPING nativeMap=add(&gpu[0],&native);gpu[0].eligible=1;
 assert(!vas[0].pFullBar1RootMappings);
 /* Full and dynamic eligible roots share a peer-owned memdesc. */
 PIOVAMAPPING a=add(&gpu[0],&shared),other=add(&gpu[1],&shared),middle=add(&gpu[0],&extra),head=add(&gpu[0],&extra);
 listRemove(&middle->pPhysMemDesc->iommuMappings,middle);iovaspaceDestroyMapping(&vas[0],middle);
 assert(head->pFullBar1VasNext==a&&a->pFullBar1VasPrev==head);
 iovaspaceDrainFullBar1Mappings(&gpu[0]);
 assert(!vas[0].pFullBar1RootMappings&&vas[0].mappingCount==1&&unmapped[0]==3);
 assert(native.iommuMappings.base.next==&nativeMap->node&&nativeMap->node.next==&native.iommuMappings.base);
 listRemove(&nativeMap->pPhysMemDesc->iommuMappings,nativeMap);iovaspaceDestroyMapping(&vas[0],nativeMap);
 assert(vas[0].mappingCount==0&&unmapped[0]==4);
 /* The surviving peer's memdesc list and VAS tracker are untouched. */
 assert(shared.iommuMappings.base.next==&other->node&&other->node.next==&shared.iommuMappings.base);
 assert(extra.iommuMappings.base.next==&extra.iommuMappings.base);
 assert(vas[1].mappingCount==1&&vas[1].pFullBar1RootMappings==other&&unmapped[1]==0);
 iovaspaceDrainFullBar1Mappings(&gpu[0]);assert(unmapped[0]==4); /* idempotent */
 iovaspaceDrainFullBar1Mappings(&gpu[1]);
 assert(vas[1].mappingCount==0&&unmapped[1]==1&&shared.iommuMappings.base.next==&shared.iommuMappings.base);
 /* Dynamic eligibility alone is enough to participate in the drain. */
 gpu[1].eligible=2;PIOVAMAPPING dynamic=add(&gpu[1],&shared);
 assert(vas[1].pFullBar1RootMappings==dynamic);
 iovaspaceDrainFullBar1Mappings(&gpu[1]);assert(!vas[1].mappingCount&&shared.iommuMappings.base.next==&shared.iommuMappings.base);
 /* Ineligible maps are destroyed through the normal path, not the drain. */
 gpu[0].eligible=0;PIOVAMAPPING skipped=add(&gpu[0],&shared);assert(!vas[0].pFullBar1RootMappings);
 iovaspaceDrainFullBar1Mappings(&gpu[0]);assert(shared.iommuMappings.base.next==&skipped->node);
 listRemove(&skipped->pPhysMemDesc->iommuMappings,skipped);iovaspaceDestroyMapping(&vas[0],skipped);
 puts("PASS 620 lifetime: memdesc unlink before destroy, full/dynamic roots tracked, untrack on manual destroy, peer and native maps preserved, idempotent drain, ineligible maps excluded");
 return 0;
}
'''
functions=''.join(extract(n)for n in ('_iovaspaceTrackFullBar1Root','_iovaspaceUntrackFullBar1Root','iovaspaceDrainFullBar1Mappings'))
with tempfile.TemporaryDirectory()as t:
 c=Path(t)/'lifetime.c';b=Path(t)/'lifetime';c.write_text(pre+functions+main)
 subprocess.run(['cc','-O2','-Wall','-Wextra','-Werror',str(c),'-o',str(b)],check=True)
 subprocess.run([str(b)],check=True)
