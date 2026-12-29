#pragma once
#include <string>
#include <algorithm>
#include <cassert>
#include <cstring>
extern std::string rx,tx;
extern bool connected,blocked;
inline bool usb_serial_jtag_is_connected(){return connected;}
inline int usb_serial_jtag_read_bytes(char *s,size_t n,unsigned wait){
    assert(!wait);
    n=std::min(n,rx.size());
    std::memcpy(s,rx.data(),n);
    rx.erase(0,n);
    return n;
}
inline int usb_serial_jtag_write_bytes(const char *s,int n,unsigned wait){
    assert(!wait);
    if(blocked)return 0;
    tx.append(s,n);
    return n;
}
