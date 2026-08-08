"""add dm_rooms and direct_messages

Revision ID: 1136b85108fd
Revises: ec1386fb323c
Create Date: 2026-08-08 00:00:01.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '1136b85108fd'
down_revision = 'ec1386fb323c'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'dm_rooms',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('user_one_id', sa.UUID(), nullable=False),
        sa.Column('user_two_id', sa.UUID(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['user_one_id'], ['users.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_two_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('user_one_id', 'user_two_id', name='unique_user_dm_pair'),
        sa.CheckConstraint('user_one_id < user_two_id', name='ck_dm_room_user_order'),
    )

    op.create_table(
        'direct_messages',
        sa.Column(
            'id',
            sa.Integer().with_variant(sa.BigInteger(), 'postgresql'),
            autoincrement=True,
            nullable=False,
        ),
        sa.Column('room_id', sa.String(length=36), nullable=False),
        sa.Column('sender_id', sa.UUID(), nullable=False),
        sa.Column('encrypted_content', sa.LargeBinary(), nullable=True),
        sa.Column('media_url', sa.String(length=512), nullable=True),
        sa.Column('media_type', sa.String(length=32), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.Column('delivered_at', sa.DateTime(), nullable=True),
        sa.Column('read_at', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['room_id'], ['dm_rooms.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['sender_id'], ['users.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    with op.batch_alter_table('direct_messages', schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f('ix_direct_messages_created_at'), ['created_at'], unique=False
        )
        batch_op.create_index(
            batch_op.f('ix_direct_messages_room_id'), ['room_id'], unique=False
        )
        batch_op.create_index(
            'ix_direct_messages_room_id_id', ['room_id', 'id'], unique=False
        )


def downgrade():
    with op.batch_alter_table('direct_messages', schema=None) as batch_op:
        batch_op.drop_index('ix_direct_messages_room_id_id')
        batch_op.drop_index(batch_op.f('ix_direct_messages_room_id'))
        batch_op.drop_index(batch_op.f('ix_direct_messages_created_at'))

    op.drop_table('direct_messages')
    op.drop_table('dm_rooms')
