----------------------------- MODULE auth_sessions -----------------------------
EXTENDS Naturals, FiniteSets, TLC

CONSTANTS Users, Tokens, Keys, MaxAttempts

ASSUME
    /\ Users # {}
    /\ Tokens # {}
    /\ Keys # {}
    /\ MaxAttempts \in Nat
    /\ MaxAttempts > 0

DefaultUser == CHOOSE u \in Users: TRUE
DefaultToken == CHOOSE t \in Tokens: TRUE
DefaultKey == CHOOSE k \in Keys: TRUE

LoginStatus == {"none", "success", "failure", "blocked"}

SessionRecord ==
    [
        exists: BOOLEAN,
        user: Users,
        revoked: BOOLEAN,
        expired: BOOLEAN
    ]

VARIABLES
    sessionState,
    loginBuckets,
    registerBuckets,
    lastCheckAccepted,
    lastCheckedToken,
    lastLoginStatus,
    issuedToken

Vars ==
    <<
        sessionState,
        loginBuckets,
        registerBuckets,
        lastCheckAccepted,
        lastCheckedToken,
        lastLoginStatus,
        issuedToken
    >>

IsLiveIn(ss, t) ==
    /\ ss[t].exists
    /\ ~ss[t].revoked
    /\ ~ss[t].expired

ResetCheck ==
    /\ lastCheckAccepted' = FALSE
    /\ lastCheckedToken' = DefaultToken

ResetLogin ==
    /\ lastLoginStatus' = "none"
    /\ issuedToken' = DefaultToken

Init ==
    /\ sessionState =
        [
            t \in Tokens |->
                [
                    exists |-> FALSE,
                    user |-> DefaultUser,
                    revoked |-> FALSE,
                    expired |-> FALSE
                ]
        ]
    /\ loginBuckets = [k \in Keys |-> 0]
    /\ registerBuckets = [k \in Keys |-> 0]
    /\ lastCheckAccepted = FALSE
    /\ lastCheckedToken = DefaultToken
    /\ lastLoginStatus = "none"
    /\ issuedToken = DefaultToken

LoginSuccess(u, k, t) ==
    /\ u \in Users
    /\ k \in Keys
    /\ t \in Tokens
    /\ loginBuckets[k] < MaxAttempts
    /\ ~sessionState[t].exists
    /\ sessionState' =
        [
            sessionState EXCEPT
                ![t] =
                    [
                        exists |-> TRUE,
                        user |-> u,
                        revoked |-> FALSE,
                        expired |-> FALSE
                    ]
        ]
    /\ loginBuckets' = [loginBuckets EXCEPT ![k] = 0]
    /\ registerBuckets' = registerBuckets
    /\ ResetCheck
    /\ lastLoginStatus' = "success"
    /\ issuedToken' = t

LoginFailure(k) ==
    /\ k \in Keys
    /\ loginBuckets[k] < MaxAttempts
    /\ sessionState' = sessionState
    /\ loginBuckets' = [loginBuckets EXCEPT ![k] = @ + 1]
    /\ registerBuckets' = registerBuckets
    /\ ResetCheck
    /\ lastLoginStatus' = "failure"
    /\ issuedToken' = DefaultToken

LoginBlocked(k) ==
    /\ k \in Keys
    /\ loginBuckets[k] >= MaxAttempts
    /\ sessionState' = sessionState
    /\ loginBuckets' = loginBuckets
    /\ registerBuckets' = registerBuckets
    /\ ResetCheck
    /\ lastLoginStatus' = "blocked"
    /\ issuedToken' = DefaultToken

RegisterSuccess(k) ==
    /\ k \in Keys
    /\ registerBuckets[k] < MaxAttempts
    /\ sessionState' = sessionState
    /\ loginBuckets' = loginBuckets
    /\ registerBuckets' = [registerBuckets EXCEPT ![k] = @ + 1]
    /\ ResetCheck
    /\ ResetLogin

RegisterBlocked(k) ==
    /\ k \in Keys
    /\ registerBuckets[k] >= MaxAttempts
    /\ sessionState' = sessionState
    /\ loginBuckets' = loginBuckets
    /\ registerBuckets' = registerBuckets
    /\ ResetCheck
    /\ ResetLogin

ResetLoginWindow(k) ==
    /\ k \in Keys
    /\ sessionState' = sessionState
    /\ loginBuckets' = [loginBuckets EXCEPT ![k] = 0]
    /\ registerBuckets' = registerBuckets
    /\ ResetCheck
    /\ ResetLogin

ResetRegisterWindow(k) ==
    /\ k \in Keys
    /\ sessionState' = sessionState
    /\ loginBuckets' = loginBuckets
    /\ registerBuckets' = [registerBuckets EXCEPT ![k] = 0]
    /\ ResetCheck
    /\ ResetLogin

CheckSessionSuccess(t) ==
    /\ t \in Tokens
    /\ IsLiveIn(sessionState, t)
    /\ UNCHANGED <<sessionState, loginBuckets, registerBuckets>>
    /\ lastCheckAccepted' = TRUE
    /\ lastCheckedToken' = t
    /\ ResetLogin

CheckSessionFailure(t) ==
    /\ t \in Tokens
    /\ ~IsLiveIn(sessionState, t)
    /\ UNCHANGED <<sessionState, loginBuckets, registerBuckets>>
    /\ lastCheckAccepted' = FALSE
    /\ lastCheckedToken' = t
    /\ ResetLogin

RevokeSession(t) ==
    /\ t \in Tokens
    /\ IsLiveIn(sessionState, t)
    /\ sessionState' = [sessionState EXCEPT ![t].revoked = TRUE]
    /\ loginBuckets' = loginBuckets
    /\ registerBuckets' = registerBuckets
    /\ ResetCheck
    /\ ResetLogin

ExpireSession(t) ==
    /\ t \in Tokens
    /\ sessionState[t].exists
    /\ ~sessionState[t].expired
    /\ sessionState' = [sessionState EXCEPT ![t].expired = TRUE]
    /\ loginBuckets' = loginBuckets
    /\ registerBuckets' = registerBuckets
    /\ ResetCheck
    /\ ResetLogin

Restart ==
    /\ sessionState' = sessionState
    /\ loginBuckets' = [k \in Keys |-> 0]
    /\ registerBuckets' = [k \in Keys |-> 0]
    /\ ResetCheck
    /\ ResetLogin

Next ==
    \/ \E u \in Users, k \in Keys, t \in Tokens: LoginSuccess(u, k, t)
    \/ \E k \in Keys: LoginFailure(k)
    \/ \E k \in Keys: LoginBlocked(k)
    \/ \E k \in Keys: RegisterSuccess(k)
    \/ \E k \in Keys: RegisterBlocked(k)
    \/ \E k \in Keys: ResetLoginWindow(k)
    \/ \E k \in Keys: ResetRegisterWindow(k)
    \/ \E t \in Tokens: CheckSessionSuccess(t)
    \/ \E t \in Tokens: CheckSessionFailure(t)
    \/ \E t \in Tokens: RevokeSession(t)
    \/ \E t \in Tokens: ExpireSession(t)
    \/ Restart

TypeInv ==
    /\ sessionState \in [Tokens -> SessionRecord]
    /\ loginBuckets \in [Keys -> 0..MaxAttempts]
    /\ registerBuckets \in [Keys -> 0..MaxAttempts]
    /\ lastCheckAccepted \in BOOLEAN
    /\ lastCheckedToken \in Tokens
    /\ lastLoginStatus \in LoginStatus
    /\ issuedToken \in Tokens

InvA1 ==
    lastCheckAccepted => IsLiveIn(sessionState, lastCheckedToken)

InvA2 ==
    \A t \in Tokens:
        /\ sessionState[t].revoked => ~IsLiveIn(sessionState, t)
        /\ sessionState[t].expired => ~IsLiveIn(sessionState, t)

InvA5 ==
    \A k \in Keys:
        /\ loginBuckets[k] <= MaxAttempts
        /\ registerBuckets[k] <= MaxAttempts

PropA2RevokedAbsorbing ==
    [][\A t \in Tokens: sessionState[t].revoked => sessionState'[t].revoked]_Vars

PropA2ExpiredAbsorbing ==
    [][\A t \in Tokens: sessionState[t].expired => sessionState'[t].expired]_Vars

PropA3SuccessIssuesFreshLiveSession ==
    [][
        (lastLoginStatus' = "success") =>
            /\ issuedToken' \in Tokens
            /\ ~sessionState[issuedToken'].exists
            /\ IsLiveIn(sessionState', issuedToken')
    ]_Vars

PropA3FailureLeavesSessionsUnchanged ==
    [][
        ((lastLoginStatus' = "failure") \/ (lastLoginStatus' = "blocked")) =>
            sessionState' = sessionState
    ]_Vars

Spec == Init /\ [][Next]_Vars

=============================================================================
