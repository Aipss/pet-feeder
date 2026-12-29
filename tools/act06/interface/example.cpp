#include "transactions.hpp"
#include <iostream>
int main() {
    using namespace act06;
    MockActuator motor;
    Transactions tx(motor,7);
    motor.initialize();
    motor.enable_requests();
    if (!motor.grant_simulation(1)) return 1;
    Command cmd{7,42,9,Action::NEUTRAL_CANDIDATE,100,0,Source::Test};
    const auto receipt=tx.submit(cmd);
    if (receipt.result!=Result::ACCEPTED) return 2;
    if (!tx.acknowledge(7,receipt.ticket,10)) return 3;
    tx.advance(7,receipt.ticket,60);
    tx.advance(7,receipt.ticket,160);
    const auto reply=tx.query(7,receipt.ticket);
    if (reply.status!=Lookup::FOUND || reply.record->execution!=Execution::COMPLETED) return 4;
    const auto &s=reply.record->evidence;
    std::cout<<"SIMULATION boot=7 business=42 command=9 ticket="<<receipt.ticket
             <<" candidate_us="<<s.candidate_us<<" estimated="<<s.motion_estimated_complete
             <<" verified="<<s.physical_position_verified
             <<" rail=UNKNOWN motion=UNKNOWN review="<<s.review_required<<"\n";
    return s.review_required ? 0 : 5;
}
