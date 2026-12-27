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
    IF    int($RFS_ITERATION) % 3 == 0
        Sleep    0.41
        Fail    Deliberate checkout timeout
    ELSE
        Sleep    0.12
    END
