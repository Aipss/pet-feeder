#pragma once
// Copy to onenet_credentials.private.hpp. Enter only the device-scoped token.
inline constexpr char onenet_product[] = "di441sJSxa";
inline constexpr char onenet_device[] = "PetFeeder-001";
inline constexpr char onenet_host[] = "mqttstls.heclouds.com";
inline constexpr char onenet_token[] = "version=2018-10-31&res=products%2Fdi441sJSxa%2Fdevices%2FPetFeeder-001&et=1796853243&method=sha256&sign=2AWu5tu%2BdwBQisNHVhp2kIILol%2FPS4ehE7UGm9FVjRc%3D";
// Optional approved OneNET CA PEM. Empty selects the IDF certificate bundle.
inline constexpr char onenet_ca_pem[] = "";
