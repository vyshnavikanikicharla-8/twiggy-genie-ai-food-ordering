import os
import tempfile
os.environ['TWIGGY_DB']=tempfile.mktemp(suffix='.db')
import pytest
from fastapi import HTTPException
from app import Profile,create_user,user_for,add,preview,place

def test_allergen_block():
    u=user_for(create_user(Profile(diet='veg',allergens=['peanut']))['token'])
    with pytest.raises(HTTPException): add(u,2)

def test_confirmation_required_and_one_use():
    u=user_for(create_user(Profile())['token']); add(u,1)
    with pytest.raises(HTTPException): place(u,'fake')
    p=preview(u); place(u,p['confirmation_id'])
    with pytest.raises(HTTPException): place(u,p['confirmation_id'])
