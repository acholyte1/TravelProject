-- Select the target database and verify both name columns before applying.
-- The existing column collations define equality. Multiple NULL Korean names are allowed.
ALTER TABLE country_list
    ADD CONSTRAINT uq_country_list_country_name UNIQUE (country_name),
    ADD CONSTRAINT uq_country_list_country_name_ko UNIQUE (country_name_ko);

-- Recovery after a successful apply, if needed:
-- ALTER TABLE country_list
--     DROP INDEX uq_country_list_country_name,
--     DROP INDEX uq_country_list_country_name_ko;
