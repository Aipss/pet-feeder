// One JSON request per line. Hold the same in-memory schedule between calls.
#include "protocol.hpp"
#include <iostream>
#include <string>
int main(){
    using namespace petfeeder::onenet;
    Topics topics{};
    if (!topics.init("abc", "dev") ||
        topics.match("$sys/abc/dev/thing/service/schedule_notice/invoke") != Topic::Schedule)
        return 1;
    Payload ack;
    int64_t now;
    std::string body;
    while(std::cin >> now && std::getline(std::cin, body)) {
        if (schedule_notice(ack,body,now)) std::cout.write(ack.text.data(),ack.size);
        else std::cout << "{}";
        std::cout << std::endl;
    }
}
