// Negative control: replay with ONLY the unwrapped firmware quota, no D history.
#define D03_EMBED_FIXTURE
#include "../d03/run.cpp"
#include <cstddef>
int main(int argc,char **argv){
    require(argc==2);
    if(string(argv[1])=="layout"){
        cout<<sizeof(Image)<<" "<<offsetof(Image,quota)<<" "<<sizeof(fd::Ledger)<<" "
            <<offsetof(fd::Ledger,recent)<<" "<<offsetof(fd::Ledger,used_mg)<<" "
            <<offsetof(fd::Ledger,flags)<<" "<<offsetof(fd::Ledger,version)<<" "
            <<offsetof(Image,rows)+offsetof(Entry,request_id)<<endl;
        return 0;
    }
    Store s(true);
    ifstream f("bare",ios::binary);
    auto &q=s.data.quota;
    require(bool(f.read(reinterpret_cast<char*>(&q),sizeof q)) && fd::valid_ledger(q));
    ++s.data.boot;
    Runner r(s,false);
    r.base=2000000;
    r.run(123,1,20,"original");
    cout<<"BARE "<<s.data.rows[0].state<<endl;
}
