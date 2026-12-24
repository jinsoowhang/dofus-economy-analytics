"""Keep current recipes in their versioned game dataset."""

from sqlalchemy import and_, func, or_, select

from dofus_touch_economy.models import ImportBatch, Item, Recipe, SourceRecord

DOFUS_3_RECIPE_DATASET = "dofus_pc_release"


def recipe_dataset_clause(*, current: bool = True, verified_only: bool = True):
    pc_batches = select(ImportBatch.id).where(
        ImportBatch.dataset == DOFUS_3_RECIPE_DATASET,
        ImportBatch.status == "completed",
    )
    pc_sources = select(SourceRecord.id).where(SourceRecord.import_batch_id.in_(pc_batches))
    pc_items = select(Item.id).where(Item.identity_category.startswith("dofus:"))
    if current:
        latest_pc_batch = pc_batches.with_only_columns(func.max(ImportBatch.id)).scalar_subquery()
        selected_pc_sources = select(SourceRecord.id).where(
            SourceRecord.import_batch_id == latest_pc_batch
        )
    else:
        selected_pc_sources = pc_sources
    return or_(
        and_(
            Recipe.crafted_item_id.in_(pc_items),
            Recipe.source_record_id.in_(selected_pc_sources),
            *([Recipe.verified_at.is_not(None)] if verified_only else []),
        ),
        and_(
            ~pc_batches.exists(),
            Recipe.crafted_item_id.not_in(pc_items),
            Recipe.source_record_id.not_in(pc_sources),
        ),
    )
