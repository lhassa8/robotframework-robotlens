*** Test Cases ***
Checkout
    Open Basket
    Submit Order

*** Keywords ***
Open Basket
    [Documentation]    Basket
    Sleep    0.08

Submit Order
    [Documentation]    Submit
    IF    $RFS_AGENTNAME == 'delayed'
        Sleep    0.9
        IF    int($RFS_ITERATION) % 2 == 0
            Fail    Deliberate timeout on one agent
        END
    ELSE
        Sleep    0.12
    END
