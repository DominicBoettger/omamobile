// SPDX-License-Identifier: MIT
// Test-only adapter. Interleaved float stereo on stdin and stdout.
#include <assert.h>
#include <stdio.h>
#define RENDER 1
#include "../../makeup/makeup.c"

int main(int argc, char **argv)
{
    const LV2_Descriptor *d = lv2_descriptor(0);
    assert(d && !lv2_descriptor(1));
    assert(!d->instantiate(d,44100,NULL,NULL) && !d->instantiate(d,NAN,NULL,NULL));
    struct plugin *p = d->instantiate(d,48000,NULL,NULL);
    assert(p && argc <= 3);
    if (argc > 1) {
        assert(!strcmp(argv[1],"3") || !strcmp(argv[1],"6"));
        if (!strcmp(argv[1],"3"))
            p->maximum = 1.4125375446227544;
    }
    unsigned quantum = argc == 3 ? atoi(argv[2]) : 257;
    assert(quantum && quantum <= 1024);
    float ports[4][1024] = {0}, io[1024][2];
    for (unsigned j = 0; j < 4; j++)
        d->connect_port(p,j,ports[j]);
    ports[0][0] = 1;
    d->run(p,95);
    d->deactivate(p);
    float latency=-1;
    d->connect_port(p,4,&latency);
    d->activate(p);
    for (unsigned closed=1; ; closed--) {
        atomic_store(&p->lid.closed,closed);
        d->run(p,1024);
        d->run(p,1024);
        d->run(p,351);
        assert(p->s.mix == (closed ? 2399u : 1u));
        d->run(p,1);
        assert(p->s.mix == (closed ? 2400u : 0u));
        assert(p->s.index == (closed ? 96u : 192u));
        if (!closed) break;
    }
    d->deactivate(p);
    atomic_store(&p->lid.closed,getenv("FOLDED")!=NULL);
    d->activate(p);
    assert(latency==2304);
    d->run(p,0);
    size_t n;
    while ((n=fread(io,sizeof(io[0]),quantum,stdin))) {
        for (unsigned i=0;i<n;i++)
            for (unsigned j=0;j<2;j++)
                ports[j][i]=io[i][j];
        d->run(p,n);
        for (unsigned i=0;i<n;i++)
            for (unsigned j=0;j<2;j++)
                io[i][j]=ports[j+2][i];
        assert(fwrite(io,sizeof(io[0]),n,stdout)==n);
    }
    d->cleanup(p);
    return ferror(stdin) || fflush(stdout);
}
