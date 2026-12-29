#pragma once
#include <cstring>
#include <cstdint>

struct Crash {
    unsigned magic,boot,phase,sid,core,exception,pc;
};
static Crash previous{};
#ifdef ESP_PLATFORM
#include "esp_app_desc.h"
#include "esp_private/panic_internal.h"
#include "mbedtls/pk.h"
#include "mbedtls/sha256.h"
#include "public.hpp"

// Keep the SDK panic printer/backtrace. No locks, drivers or flash writes here.
static RTC_NOINIT_ATTR volatile Crash rtc;
extern "C" void __real_esp_panic_handler(panic_info_t *);
extern "C" void IRAM_ATTR __wrap_esp_panic_handler(panic_info_t *p){
    REG_WRITE(GPIO_OUT_W1TC_REG,2);
    REG_WRITE(GPIO_ENABLE_W1TC_REG,4);
    REG_SET_BIT(GPIO_FUNC2_OUT_SEL_CFG_REG,GPIO_FUNC2_OEN_SEL);
    if(p){
        rtc.core=p->core;
        rtc.exception=p->exception;
        rtc.pc=reinterpret_cast<uintptr_t>(p->addr);
        rtc.magic=0x41430404;
    }
    __real_esp_panic_handler(p);
}
static void crash_init(unsigned boot,unsigned reset){
    if(reset==ESP_RST_PANIC && rtc.magic==0x41430404)
        previous={1,rtc.boot,rtc.phase,rtc.sid,rtc.core,rtc.exception,rtc.pc};
    rtc.magic=0;
    rtc.boot=boot; rtc.phase=0; rtc.sid=0;
}
static bool verify_signature(const unsigned char *signature,size_t size,unsigned boot,const unsigned char *evidence){
    unsigned char message[73]={'A','C','T','0','4'}, hash[32];
    memcpy(message+5,&boot,4); // ESP32-S3 little endian
    memcpy(message+9,esp_app_get_description()->app_elf_sha256,32);
    memcpy(message+41,evidence,32);
    mbedtls_pk_context pk;
    mbedtls_pk_init(&pk);
    bool ok=!mbedtls_sha256(message,sizeof(message),hash,0) &&
        !mbedtls_pk_parse_public_key(&pk,public_der,sizeof(public_der)) &&
        !mbedtls_pk_verify(&pk,MBEDTLS_MD_SHA256,hash,sizeof(hash),signature,size);
    mbedtls_pk_free(&pk);
    return ok;
}
#else
static Crash rtc{};
static void crash_init(unsigned boot,unsigned){rtc.boot=boot;}
#endif
static bool permit(const char *hex,unsigned boot){
    unsigned char raw[104]{};
    size_t n=strlen(hex);
    if(n<80 || n>sizeof(raw)*2 || n%2)return false;
    for(size_t i=0;i<n;i++){
        char x=hex[i];
        unsigned v=x>='0'&&x<='9'?x-'0':x>='a'&&x<='f'?x-'a'+10:16;
        if(v>15)return false;
        raw[i/2]=(raw[i/2]<<4)|v;
    }
    return verify_signature(raw+32,n/2-32,boot,raw);
}
