#include "actuator_port.hpp"
#include <iostream>
int main() {
    using namespace act06;
    MockActuator motor;
    motor.initialize();
    motor.enable_requests();
    if (!motor.grant_simulation(1)) return 1;
    Request q{1,Action::NEUTRAL_CANDIDATE,100,Source::Test,0,1,42};
    if (motor.submit(q)!=Result::ACCEPTED) return 2;
    motor.tick(1,1,60);
    motor.tick(1,1,160);
    std::cout<<"SIMULATION candidate_us="<<motor.state().candidate_us
             <<" estimated="<<motor.state().motion_estimated_complete
             <<" verified="<<motor.state().physical_position_verified
             <<" rail=UNKNOWN motion=UNKNOWN review="<<motor.state().review_required<<"\n";
    return motor.state().phase==Phase::Review ? 0 : 3;
}
