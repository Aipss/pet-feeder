#pragma once
inline unsigned esp_random(){static unsigned n=100;return ++n;}
