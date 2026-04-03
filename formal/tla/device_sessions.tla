----------------------------- MODULE device_sessions -----------------------------
EXTENDS Naturals, FiniteSets, TLC

CONSTANTS Users, Tokens, Devices

ASSUME
    /\ Users # {}
    /\ Tokens # {}
    /\ Devices # {}

DefaultUser == CHOOSE u \in Users: TRUE
DefaultToken == CHOOSE t \in Tokens: TRUE
DefaultDevice == CHOOSE d \in Devices: TRUE

SessionRecord ==
    [
        exists: BOOLEAN,
        user: Users,
        revoked: BOOLEAN,
        expired: BOOLEAN,
        bound: BOOLEAN,
        device: Devices
    ]

VARIABLES
    sessionState,
    activeDevicePresent,
    activeDevice,
    lastDeviceCheckAccepted,
    lastDeviceCheckedToken,
    activatedThisStep,
    activatedToken,
    activatedUser,
    activatedDevice

Vars ==
    <<
        sessionState,
        activeDevicePresent,
        activeDevice,
        lastDeviceCheckAccepted,
        lastDeviceCheckedToken,
        activatedThisStep,
        activatedToken,
        activatedUser,
        activatedDevice
    >>

IsLiveSessionIn(ss, t) ==
    /\ ss[t].exists
    /\ ~ss[t].revoked
    /\ ~ss[t].expired

IsValidDeviceSessionIn(ss, adPresent, ad, t) ==
    /\ IsLiveSessionIn(ss, t)
    /\ ss[t].bound
    /\ adPresent[ss[t].user]
    /\ ad[ss[t].user] = ss[t].device

ActivatedState(ss, u, keepToken, d) ==
    [t \in Tokens |->
        IF t = keepToken
        THEN [ss[t] EXCEPT !.bound = TRUE, !.device = d]
        ELSE IF ss[t].exists /\ ss[t].user = u
             THEN [ss[t] EXCEPT !.revoked = TRUE]
             ELSE ss[t]
    ]

IsSiblingIn(ss, u, keepToken, t) ==
    /\ t # keepToken
    /\ ss[t].exists
    /\ ss[t].user = u

ResetDeviceCheck ==
    /\ lastDeviceCheckAccepted' = FALSE
    /\ lastDeviceCheckedToken' = DefaultToken

ResetActivation ==
    /\ activatedThisStep' = FALSE
    /\ activatedToken' = DefaultToken
    /\ activatedUser' = DefaultUser
    /\ activatedDevice' = DefaultDevice

Init ==
    /\ sessionState =
        [
            t \in Tokens |->
                [
                    exists |-> FALSE,
                    user |-> DefaultUser,
                    revoked |-> FALSE,
                    expired |-> FALSE,
                    bound |-> FALSE,
                    device |-> DefaultDevice
                ]
        ]
    /\ activeDevicePresent = [u \in Users |-> FALSE]
    /\ activeDevice = [u \in Users |-> DefaultDevice]
    /\ lastDeviceCheckAccepted = FALSE
    /\ lastDeviceCheckedToken = DefaultToken
    /\ activatedThisStep = FALSE
    /\ activatedToken = DefaultToken
    /\ activatedUser = DefaultUser
    /\ activatedDevice = DefaultDevice

IssueSession(u, t) ==
    /\ u \in Users
    /\ t \in Tokens
    /\ ~sessionState[t].exists
    /\ sessionState' =
        [
            sessionState EXCEPT
                ![t] =
                    [
                        exists |-> TRUE,
                        user |-> u,
                        revoked |-> FALSE,
                        expired |-> FALSE,
                        bound |-> FALSE,
                        device |-> DefaultDevice
                    ]
        ]
    /\ activeDevicePresent' = activeDevicePresent
    /\ activeDevice' = activeDevice
    /\ ResetDeviceCheck
    /\ ResetActivation

RequireDeviceSessionSuccess(t) ==
    /\ t \in Tokens
    /\ IsValidDeviceSessionIn(sessionState, activeDevicePresent, activeDevice, t)
    /\ UNCHANGED <<sessionState, activeDevicePresent, activeDevice>>
    /\ lastDeviceCheckAccepted' = TRUE
    /\ lastDeviceCheckedToken' = t
    /\ ResetActivation

RequireDeviceSessionFailure(t) ==
    /\ t \in Tokens
    /\ ~IsValidDeviceSessionIn(sessionState, activeDevicePresent, activeDevice, t)
    /\ UNCHANGED <<sessionState, activeDevicePresent, activeDevice>>
    /\ lastDeviceCheckAccepted' = FALSE
    /\ lastDeviceCheckedToken' = t
    /\ ResetActivation

RegisterDeviceAndActivate(u, t, d) ==
    /\ u \in Users
    /\ t \in Tokens
    /\ d \in Devices
    /\ IsLiveSessionIn(sessionState, t)
    /\ sessionState[t].user = u
    /\ sessionState' = ActivatedState(sessionState, u, t, d)
    /\ activeDevicePresent' = [activeDevicePresent EXCEPT ![u] = TRUE]
    /\ activeDevice' = [activeDevice EXCEPT ![u] = d]
    /\ ResetDeviceCheck
    /\ activatedThisStep' = TRUE
    /\ activatedToken' = t
    /\ activatedUser' = u
    /\ activatedDevice' = d

BindCurrentActiveDevice(u, t, d) ==
    /\ u \in Users
    /\ t \in Tokens
    /\ d \in Devices
    /\ IsLiveSessionIn(sessionState, t)
    /\ sessionState[t].user = u
    /\ activeDevicePresent[u]
    /\ activeDevice[u] = d
    /\ ~sessionState[t].bound
    /\ sessionState' = ActivatedState(sessionState, u, t, d)
    /\ activeDevicePresent' = activeDevicePresent
    /\ activeDevice' = activeDevice
    /\ ResetDeviceCheck
    /\ activatedThisStep' = TRUE
    /\ activatedToken' = t
    /\ activatedUser' = u
    /\ activatedDevice' = d

SupersedeActiveDevice(u, d) ==
    /\ u \in Users
    /\ d \in Devices
    /\ (~activeDevicePresent[u] \/ activeDevice[u] # d)
    /\ sessionState' = sessionState
    /\ activeDevicePresent' = [activeDevicePresent EXCEPT ![u] = TRUE]
    /\ activeDevice' = [activeDevice EXCEPT ![u] = d]
    /\ ResetDeviceCheck
    /\ ResetActivation

RevokeSession(t) ==
    /\ t \in Tokens
    /\ IsLiveSessionIn(sessionState, t)
    /\ sessionState' = [sessionState EXCEPT ![t].revoked = TRUE]
    /\ activeDevicePresent' = activeDevicePresent
    /\ activeDevice' = activeDevice
    /\ ResetDeviceCheck
    /\ ResetActivation

ExpireSession(t) ==
    /\ t \in Tokens
    /\ sessionState[t].exists
    /\ ~sessionState[t].expired
    /\ sessionState' = [sessionState EXCEPT ![t].expired = TRUE]
    /\ activeDevicePresent' = activeDevicePresent
    /\ activeDevice' = activeDevice
    /\ ResetDeviceCheck
    /\ ResetActivation

Next ==
    \/ \E u \in Users, t \in Tokens: IssueSession(u, t)
    \/ \E t \in Tokens: RequireDeviceSessionSuccess(t)
    \/ \E t \in Tokens: RequireDeviceSessionFailure(t)
    \/ \E u \in Users, t \in Tokens, d \in Devices: RegisterDeviceAndActivate(u, t, d)
    \/ \E u \in Users, t \in Tokens, d \in Devices: BindCurrentActiveDevice(u, t, d)
    \/ \E u \in Users, d \in Devices: SupersedeActiveDevice(u, d)
    \/ \E t \in Tokens: RevokeSession(t)
    \/ \E t \in Tokens: ExpireSession(t)

TypeInv ==
    /\ sessionState \in [Tokens -> SessionRecord]
    /\ activeDevicePresent \in [Users -> BOOLEAN]
    /\ activeDevice \in [Users -> Devices]
    /\ lastDeviceCheckAccepted \in BOOLEAN
    /\ lastDeviceCheckedToken \in Tokens
    /\ activatedThisStep \in BOOLEAN
    /\ activatedToken \in Tokens
    /\ activatedUser \in Users
    /\ activatedDevice \in Devices

InvA10 ==
    lastDeviceCheckAccepted =>
        IsValidDeviceSessionIn(
            sessionState,
            activeDevicePresent,
            activeDevice,
            lastDeviceCheckedToken
        )

ActivationPostHolds ==
    /\ IsValidDeviceSessionIn(sessionState', activeDevicePresent', activeDevice', activatedToken')
    /\ sessionState'[activatedToken'].user = activatedUser'
    /\ sessionState'[activatedToken'].device = activatedDevice'
    /\ activeDevicePresent'[activatedUser']
    /\ activeDevice'[activatedUser'] = activatedDevice'
    /\ \A t \in Tokens:
        IsSiblingIn(sessionState', activatedUser', activatedToken', t) => sessionState'[t].revoked

PropA11ActivationRevokesSiblings ==
    [][activatedThisStep' => ActivationPostHolds]_Vars

Spec == Init /\ [][Next]_Vars

=============================================================================
