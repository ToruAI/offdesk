CREATE CONSTRAINT `fde_node_id` FOR (n:`FdeNode`) REQUIRE (n.`id`) IS KEY;
CREATE CONSTRAINT `sc_datasource_name` FOR (n:`DataSource`) REQUIRE (n.`name`) IS KEY;
