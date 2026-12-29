#pragma once
// Private, local Linux fixture directory. One writer. Never auto-commission.
#include "feeding/controller.hpp"
#include <openssl/sha.h>
#include <sys/file.h>
#include <unistd.h>
#include <fcntl.h>
#include <cstring>
#include <string>
#include <fstream>
#include <iostream>
#include <stdexcept>

namespace fd=petfeeder::feeding;
using Digest=std::array<unsigned char,32>;
inline Digest digest(const void *p,size_t n){
    Digest d{};
    SHA256(static_cast<const unsigned char*>(p),n,d.data());
    return d;
}
inline void require(bool ok){
    if(!ok) throw std::runtime_error("HOLD");
}
struct Move {
    uint64_t command_id{};
    uint32_t ticket{},stop_ticket{};
    int64_t at{};
    int command{};
    bool ack{},execution_completed{},pwm_finished{},gpio1_low{};
    bool physical_stop_confirmed{},position_confirmed{};
    char stop[24]="UNKNOWN";
};
struct Entry {
    uint64_t request_id{},boot_id{};
    Digest payload{};
    int source{},action_seq{},failure_reason{};
    float target{},h0{},b0{},h1{},b1{},delivered{},residual{};
    int64_t created_at{},updated_at{};
    bool accepted{},weight_confirmed{},terminal{};
    char backend[12]="SIMULATION",state[32]="CREATED";
    Move actions[12]{};
};
struct Image {
    uint32_t schema_version=3,count{};
    uint64_t boot{},last_command{};
    fd::Ledger quota{};
    Entry rows[128]{};
};
struct Store final:fd::Store {
    Image data{};
    int lockfd,dir;
    std::string injection;
    explicit Store(bool create){
        dir=open(".",O_RDONLY|O_DIRECTORY);
        lockfd=open("lock",O_RDWR|O_CREAT|O_NOFOLLOW,0600);
        require(dir>=0 && lockfd>=0 && !flock(lockfd,LOCK_EX|LOCK_NB));
        if(create){
            require(!mkdir_marker());
            return;
        }
        std::ifstream f("ledger",std::ios::binary);
        Digest check{};
        f.read(reinterpret_cast<char*>(&data),sizeof data);
        f.read(reinterpret_cast<char*>(&check),sizeof check);
        require(f.good() && f.peek()==EOF && check==digest(&data,sizeof data));
        require(data.schema_version==3 && data.count<=128 && fd::valid_ledger(data.quota));
    }
    int mkdir_marker(){
        int fd=open("commissioned",O_CREAT|O_EXCL|O_WRONLY,0600);
        require(fd>=0 && access("ledger",F_OK)!=0 && !close(fd));
        return fsync(dir);
    }
    ~Store(){close(lockfd);close(dir);}
    void flush(){
        Digest check=digest(&data,sizeof data);
        int fd=open("next",O_CREAT|O_WRONLY|O_TRUNC|O_NOFOLLOW,0600);
        require(fd>=0);
        if(injection=="R17"){
            close(fd);
            require(write(fd,&data,sizeof data)==sizeof data);
        }
        require(write(fd,&data,sizeof data)==sizeof data);
        if(injection=="R15") _exit(75);
        require(write(fd,&check,sizeof check)==sizeof check);
        require(!fsync(fd) && !close(fd) && !rename("next","ledger") && !fsync(dir));
    }
    fd::LedgerStatus load(fd::Ledger &v) override {
        v=data.quota;
        return v.time_floor?fd::LedgerStatus::Valid:fd::LedgerStatus::Missing;
    }
    bool save(const fd::Ledger &v) override {
        require(fd::valid_ledger(v));
        data.quota=v;
        flush();
        return true;
    }
    Entry *find(uint64_t id){
        for(unsigned j=0;j<data.count;j++) if(data.rows[j].request_id==id)return &data.rows[j];
        return nullptr;
    }
    bool recover(){
        bool blocked=data.quota.flags&(fd::Ledger::pending|fd::Ledger::fault);
        for(unsigned j=0;j<data.count;j++){
            auto &e=data.rows[j];
            if(!e.terminal){
                blocked=true;
                if(strcmp(e.state,"STOP_UNKNOWN")) strcpy(e.state,"INTERRUPTED");
            }
        }
        return blocked;
    }
};
