----------------------------- MODULE devices -----------------------------
EXTENDS Naturals, FiniteSets, TLC

CONSTANTS Users, Devices

ASSUME
    /\ Users # {}
    /\ Devices # {}

DefaultUser == CHOOSE u \in Users: TRUE
DefaultDevice == CHOOSE d \in Devices: TRUE

DeviceRecord ==
    [
        exists: BOOLEAN,
        user: Users,
        active: BOOLEAN,
        currentSPK: BOOLEAN,
        currentSPKExpired: BOOLEAN
    ]

VARIABLES
    deviceState,
    lastBundleSuccess,
    lastBundleRequestedUser,
    lastBundleDevice

Vars ==
    <<
        deviceState,
        lastBundleSuccess,
        lastBundleRequestedUser,
        lastBundleDevice
    >>

ActiveDevices(u) ==
    {d \in Devices: deviceState[d].exists /\ deviceState[d].active /\ deviceState[d].user = u}

HasServableBundle(u) ==
    \E d \in Devices:
        /\ deviceState[d].exists
        /\ deviceState[d].active
        /\ deviceState[d].user = u
        /\ deviceState[d].currentSPK
        /\ ~deviceState[d].currentSPKExpired

ResetBundle ==
    /\ lastBundleSuccess' = FALSE
    /\ lastBundleRequestedUser' = DefaultUser
    /\ lastBundleDevice' = DefaultDevice

Init ==
    /\ deviceState =
        [
            d \in Devices |->
                [
                    exists |-> FALSE,
                    user |-> DefaultUser,
                    active |-> FALSE,
                    currentSPK |-> FALSE,
                    currentSPKExpired |-> FALSE
                ]
        ]
    /\ lastBundleSuccess = FALSE
    /\ lastBundleRequestedUser = DefaultUser
    /\ lastBundleDevice = DefaultDevice

RegisterDevice(u, d) ==
    /\ u \in Users
    /\ d \in Devices
    /\ ~deviceState[d].exists
    /\ deviceState' =
        [d2 \in Devices |->
            IF d2 = d
            THEN
                [
                    exists |-> TRUE,
                    user |-> u,
                    active |-> TRUE,
                    currentSPK |-> TRUE,
                    currentSPKExpired |-> FALSE
                ]
            ELSE IF deviceState[d2].exists /\ deviceState[d2].user = u
                 THEN [deviceState[d2] EXCEPT !.active = FALSE]
                 ELSE deviceState[d2]
        ]
    /\ ResetBundle

RotateCurrentSPK(d) ==
    /\ d \in Devices
    /\ deviceState[d].exists
    /\ deviceState[d].active
    /\ deviceState' =
        [
            deviceState EXCEPT
                ![d].currentSPK = TRUE,
                ![d].currentSPKExpired = FALSE
        ]
    /\ ResetBundle

ExpireCurrentSPK(d) ==
    /\ d \in Devices
    /\ deviceState[d].exists
    /\ deviceState[d].currentSPK
    /\ ~deviceState[d].currentSPKExpired
    /\ deviceState' = [deviceState EXCEPT ![d].currentSPKExpired = TRUE]
    /\ ResetBundle

LoseCurrentSPK(d) ==
    /\ d \in Devices
    /\ deviceState[d].exists
    /\ deviceState[d].currentSPK
    /\ deviceState' =
        [
            deviceState EXCEPT
                ![d].currentSPK = FALSE,
                ![d].currentSPKExpired = FALSE
        ]
    /\ ResetBundle

ClaimBundleSuccess(u, d) ==
    /\ u \in Users
    /\ d \in Devices
    /\ deviceState[d].exists
    /\ deviceState[d].active
    /\ deviceState[d].user = u
    /\ deviceState[d].currentSPK
    /\ ~deviceState[d].currentSPKExpired
    /\ deviceState' = deviceState
    /\ lastBundleSuccess' = TRUE
    /\ lastBundleRequestedUser' = u
    /\ lastBundleDevice' = d

ClaimBundleNotFound(u) ==
    /\ u \in Users
    /\ ~HasServableBundle(u)
    /\ deviceState' = deviceState
    /\ lastBundleSuccess' = FALSE
    /\ lastBundleRequestedUser' = u
    /\ lastBundleDevice' = DefaultDevice

Next ==
    \/ \E u \in Users, d \in Devices: RegisterDevice(u, d)
    \/ \E d \in Devices: RotateCurrentSPK(d)
    \/ \E d \in Devices: ExpireCurrentSPK(d)
    \/ \E d \in Devices: LoseCurrentSPK(d)
    \/ \E u \in Users, d \in Devices: ClaimBundleSuccess(u, d)
    \/ \E u \in Users: ClaimBundleNotFound(u)

TypeInv ==
    /\ deviceState \in [Devices -> DeviceRecord]
    /\ lastBundleSuccess \in BOOLEAN
    /\ lastBundleRequestedUser \in Users
    /\ lastBundleDevice \in Devices

InvA6 ==
    \A u \in Users: Cardinality(ActiveDevices(u)) <= 1

InvA9 ==
    lastBundleSuccess =>
        /\ deviceState[lastBundleDevice].exists
        /\ deviceState[lastBundleDevice].active
        /\ deviceState[lastBundleDevice].user = lastBundleRequestedUser
        /\ deviceState[lastBundleDevice].currentSPK
        /\ ~deviceState[lastBundleDevice].currentSPKExpired

Spec == Init /\ [][Next]_Vars

=============================================================================
