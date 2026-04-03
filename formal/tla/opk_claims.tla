----------------------------- MODULE opk_claims -----------------------------
EXTENDS Naturals, FiniteSets, TLC

CONSTANTS OPK1, OPK2, OPK3, OPK4

ASSUME
    /\ OPK1 # OPK2
    /\ OPK1 # OPK3
    /\ OPK1 # OPK4
    /\ OPK2 # OPK3
    /\ OPK2 # OPK4
    /\ OPK3 # OPK4

OPKs == {OPK1, OPK2, OPK3, OPK4}
DefaultOPK == OPK1

Rank(o) ==
    IF o = OPK1
    THEN 1
    ELSE IF o = OPK2
         THEN 2
         ELSE IF o = OPK3
              THEN 3
              ELSE 4

OldestAvailable(av, o) ==
    /\ o \in av
    /\ \A o2 \in av: Rank(o) <= Rank(o2)

VARIABLES
    available,
    claimed,
    claimedThisStep,
    lastClaimedOPK

Vars ==
    <<
        available,
        claimed,
        claimedThisStep,
        lastClaimedOPK
    >>

ResetClaimObservation ==
    /\ claimedThisStep' = FALSE
    /\ lastClaimedOPK' = DefaultOPK

Init ==
    /\ available = {}
    /\ claimed = {}
    /\ claimedThisStep = FALSE
    /\ lastClaimedOPK = DefaultOPK

UploadOPK(o) ==
    /\ o \in OPKs
    /\ o \notin available
    /\ o \notin claimed
    /\ available' = available \cup {o}
    /\ claimed' = claimed
    /\ ResetClaimObservation

ClaimWithOPK(o) ==
    /\ o \in OPKs
    /\ OldestAvailable(available, o)
    /\ available' = available \ {o}
    /\ claimed' = claimed \cup {o}
    /\ claimedThisStep' = TRUE
    /\ lastClaimedOPK' = o

ClaimWithoutOPK ==
    /\ available = {}
    /\ UNCHANGED <<available, claimed>>
    /\ ResetClaimObservation

Next ==
    \/ \E o \in OPKs: UploadOPK(o)
    \/ \E o \in OPKs: ClaimWithOPK(o)
    \/ ClaimWithoutOPK

TypeInv ==
    /\ available \subseteq OPKs
    /\ claimed \subseteq OPKs
    /\ claimedThisStep \in BOOLEAN
    /\ lastClaimedOPK \in OPKs

InvA8SingleUse ==
    available \cap claimed = {}

PropA8ClaimedAbsorbing ==
    [][\A o \in OPKs: o \in claimed => o \in claimed']_Vars

PropA8OldestFirst ==
    [][
        claimedThisStep' =>
            /\ lastClaimedOPK' \in available
            /\ \A o2 \in available: Rank(lastClaimedOPK') <= Rank(o2)
            /\ available' = available \ {lastClaimedOPK'}
            /\ claimed' = claimed \cup {lastClaimedOPK'}
    ]_Vars

Spec == Init /\ [][Next]_Vars

=============================================================================
